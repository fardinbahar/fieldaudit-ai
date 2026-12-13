"""Session-local request measurements. Never log prompts, keys or response text."""
from datetime import datetime, timezone
from time import perf_counter
from contextlib import contextmanager

import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx


@contextmanager
def measure(model, operation):
    event = {"Time (UTC)": datetime.now(timezone.utc).strftime("%H:%M:%S"), "Model": model,
             "Request": operation, "Status": "Failed", "Input tokens": None, "Output tokens": None,
             "Clarifications": None}
    start = perf_counter()
    try:
        yield event
        event["Status"] = "Success"
    finally:
        event["Seconds"] = round(perf_counter() - start, 3)
        if get_script_run_ctx(suppress_warning=True):
            st.session_state.setdefault("gemini_calls", []).append(event)


def show_metrics(model):
    st.subheader("AI performance")
    st.caption("Gemini · Current session only. Token counts come from the provider. Blank values indicate unavailable data.")
    events = st.session_state.get("gemini_calls", [])
    audits = [e for e in events if e["Clarifications"] is not None]
    needs = sum(e["Clarifications"] > 0 for e in audits)
    st.text(f"Configured model · {model}")
    a, b, c = st.columns(3)
    a.metric("Requests", len(events))
    b.metric("Failed", sum(e["Status"] == "Failed" for e in events))
    c.metric("Reviews needing clarification", f"{needs} / {len(audits)}" if audits else "—")
    if events:
        st.dataframe(list(reversed(events)), hide_index=True)
        st.caption("Times include the HTTP request and response parsing. Clarification frequency counts successful assessment responses including follow-ups. Feedback requests are excluded from this ratio.")
