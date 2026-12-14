"""Session-local request measurements. Never log prompts, keys or response text."""
from datetime import datetime, timezone
from time import perf_counter
from contextlib import contextmanager

import streamlit as st
from ui import heading, empty_state, metrics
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
    heading("AI performance", "Gemini requests in this session", model)
    events = st.session_state.get("gemini_calls", [])
    audits = [e for e in events if e["Clarifications"] is not None]
    needs = sum(e["Clarifications"] > 0 for e in audits)
    latency = sum(e["Seconds"] for e in events) / len(events) if events else None
    metrics([("Requests", len(events)),
             ("Failed", sum(e["Status"] == "Failed" for e in events)),
             ("Average duration", f"{latency:.2f} s" if events else "—"),
             ("Assessments needing clarification", f"{needs} / {len(audits)}" if audits else "—")])
    if not events:
        empty_state("monitoring", "No Gemini requests yet", "Request timing and available token counts will appear after your first assessment or feedback analysis.")
        return
    st.markdown("#### Request history")
    st.caption("Newest first · Blank token counts indicate unavailable provider data.")
    st.dataframe(list(reversed(events)), hide_index=True)
    st.caption("Times include request and response parsing. Clarification frequency includes successful assessments and follow-ups, excluding feedback requests.")
