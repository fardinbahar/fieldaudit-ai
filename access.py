"""Shared demo password and per-process limits. No identity or tenant isolation."""
from collections import defaultdict, deque
import hashlib
import hmac
import secrets
from threading import Lock
from time import monotonic

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

from settings import setting


class Limits:
    """Account for attempts before dispatch, including provider failures."""

    def __init__(self):
        self.events = defaultdict(deque)
        self.lock = Lock()

    def allow(self, name, maximum, seconds):
        with self.lock:
            now = monotonic()
            queue = self.events[name]
            while queue and queue[0] <= now - seconds:
                queue.popleft()
            if len(queue) >= maximum:
                return False
            queue.append(now)
            return True


# Imported modules are shared by all Streamlit sessions on one worker.
limits = Limits()
SIGNING_KEY = secrets.token_bytes(32)
DAILY = {"Gemini": 50, "Google Places": 20}


def signature(password):
    return hmac.new(SIGNING_KEY, password.encode(), hashlib.sha256).hexdigest()


def authenticated():
    password = setting("APP_PASSWORD")
    return (len(password) >= 16 and monotonic() < st.session_state.get("expires", 0)
            and hmac.compare_digest(st.session_state.get("access_tag", ""), signature(password)))


def logout():
    st.session_state.clear()


def require_access():
    if authenticated():
        return
    if "access_tag" in st.session_state:
        logout()
    password = setting("APP_PASSWORD")
    if len(password) < 16:
        st.error("Access is locked. Configure APP_PASSWORD with at least 16 characters in Streamlit Secrets or .env.")
        st.stop()
    with st.form("sign_in", clear_on_submit=True):
        entered = st.text_input("Access password", type="password", max_chars=256)
        submitted = st.form_submit_button("Sign in", type="primary")
    if submitted:
        if not limits.allow("login", 10, 300):
            st.warning("Too many sign-in attempts. Wait five minutes and try again.")
        elif hmac.compare_digest(entered.encode(), password.encode()):
            st.session_state.access_tag = signature(password)
            st.session_state.expires = monotonic() + 8 * 3600
            st.rerun()
        else:
            st.error("Incorrect password.")
    st.stop()


def reserve(service, error):
    # Local command-line smoke tests have no browser session.
    if get_script_run_ctx(suppress_warning=True):
        if not authenticated():
            raise error("Please sign in again before requesting data.")
        session = st.session_state.setdefault("request_window", [])
        now = monotonic()
        session[:] = [t for t in session if now - t < 60]
        if len(session) >= 5:
            raise error("Request limit reached. Wait a minute before trying again.")
        session.append(now)
    if not limits.allow(service, DAILY[service], 86400):
        raise error(f"{service} reached the shared 24-hour request limit. Try again later.")
