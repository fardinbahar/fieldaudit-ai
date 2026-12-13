from pathlib import Path
from access import require_access, logout
import sqlite3
import report_store
from analytics_ui import dashboard, historical
from actions import tracker
from gemini_client import configured_model
from monitoring import show_metrics
from reports import build_findings
from base64 import b64encode
from html import escape
from standards import BRAND, LOGO

import streamlit as st

from audit import Answer, Audit
from review_ui import audit_history, show_assessment
from feedback_ui import show_feedback
from standards import ADDRESS, CHECKLIST, LOCATION, RESPONSES


def show_header():
    st.html(Path(__file__).with_name("dashboard.css"))
    brand = b64encode(BRAND.read_bytes()).decode()
    logo = b64encode(LOGO.read_bytes()).decode()
    st.html(f"""
    <div class="brand">
      <img class="bp" src="data:image/png;base64,{brand}" alt="BroadPeak">
      <strong>FieldAudit AI</strong><span>Proof of concept</span>
    </div>
    <div class="site">
      <svg viewBox="0 0 560 160" aria-hidden="true" preserveAspectRatio="xMaxYMax meet">
        <circle cx="447" cy="70" r="43" fill="#f8d993"/>
        <path fill="#286855" d="M0 100 Q150 10 325 79 T560 42 V160 H0Z"/>
        <path fill="#48916b" d="M0 110 Q200 170 345 96 T560 90 V160 H0Z"/>
        <path fill="#76b47c" d="M0 122 Q165 58 340 115 T560 104 V160 H0Z"/>
        <ellipse cx="394" cy="136" rx="123" ry="16" fill="#add48b"/>
        <ellipse cx="392" cy="134" rx="10" ry="3" fill="#17483a"/>
        <path stroke="white" stroke-width="3" d="M392 134V28"/>
        <path fill="#f9ac66" d="M393 28L442 43L393 57Z"/>
      </svg>
      <div class="details"><img class="club" alt="{escape(LOCATION)}" src="data:image/{LOGO.suffix[1:]};base64,{logo}">
      <section><small>FRANCHISE OPERATIONS</small><h1>{escape(LOCATION)}</h1>
      <div>{escape(ADDRESS)}</div></section></div>
    </div>
    """)


def visit_form():
    left, right = st.columns([2, 1])
    consultant = left.text_input("Consultant name", placeholder="Full name", max_chars=100)
    audit_date = right.date_input("Audit date", format="MM/DD/YYYY")

    heading = st.empty()
    progress = st.empty()
    st.caption("Sample questions pending brand approval. Observations are optional.")
    answers = {}
    for index, (category, prompt) in enumerate(CHECKLIST.items()):
        if index % 2 == 0:
            columns = st.columns(2)
        with columns[index % 2].container(border=True):
            st.html(f'<div class="category"><span>{index + 1:02}</span>{escape(category)}</div>')
            response = st.radio(prompt, RESPONSES, index=None, horizontal=True, key=category)
            notes = st.text_area("Consultant observations", key=f"notes_{category}",
                                 placeholder="What did you observe?", height=92, max_chars=3000)
            answers[category] = Answer(response, notes)

    count = sum(answer.response is not None for answer in answers.values())
    heading.html(f'<div class="section"><b>Audit checklist</b>'
                 f'<span>{count} of {len(answers)} answered</span></div>')
    progress.progress(count / len(answers))
    photo = st.text_area("Photographic evidence description (optional)",
                         placeholder="Describe what the photo shows and where it was taken.", max_chars=3000)
    show_assessment(Audit(consultant.strip(), audit_date, LOCATION, ADDRESS, answers, photo))


def main():
    st.set_page_config(page_title="FieldAudit AI | BroadPeak", layout="wide")
    show_header()
    require_access()
    visit, overview, actions, history, feedback, performance = st.tabs([
        "Field visit", "Dashboard", "Actions", "Audit history", "Customer feedback", "AI performance"])
    with visit:
        visit_form()
    rows = []
    try:
        rows = report_store.trend_rows(LOCATION, ADDRESS)
        with overview:
            state = st.session_state
            if state.draft and not state.approved:
                st.subheader("Current draft")
                dashboard(build_findings(state.audit, state.draft), state.audit.answers, state.draft.questions)
            elif rows:
                selected = next((r for r in rows if r[0] == state.report_id), rows[-1])
                number, day, items = selected
                st.subheader(f"Approved visit · #{number}")
                st.caption(f"{day} · Demonstration findings")
                dashboard(items, report_store.load(number)["answers"], states=report_store.action_states(number))
            else:
                st.info("Generate an assessment to see property risks and suggested actions.")
            historical(rows)
        with actions:
            tracker(rows)
    except (sqlite3.Error, ValueError):
        overview.warning("Local report data unavailable. Check database access.")
        actions.warning("Unable to access saved actions.")
    with history:
        audit_history()
    with feedback:
        show_feedback(rows)
    with performance:
        show_metrics(configured_model())
    st.caption("Proof of concept · Shared demo access without individual accounts or tenant isolation.")
    st.button("Sign out", on_click=logout)


if __name__ == "__main__":
    main()
