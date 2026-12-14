"""Session draft, follow-up and human approval controls."""

from copy import deepcopy
import sqlite3

import streamlit as st
from ui import heading, empty_state

from assessment import AssessmentError, assess
import report_store
from analytics_ui import dashboard
from standards import STANDARDS
from pdf_report import filename, render_pdf
from reports import build_findings, finding_html, local_time, report_html, summary


HEADINGS = {
    "conflict": "Conflicting information detected.",
    "insufficient": "Insufficient evidence",
    "ambiguous": "Ambiguous observation",
}


def generate(audit, history):
    try:
        with st.spinner("Reviewing consultant evidence…"):
            draft = assess(audit, history)
    except AssessmentError as error:
        st.error(str(error))
        return
    # A response in another category cannot close an unanswered question.
    previous = st.session_state.draft
    if previous:
        for name, question in previous.questions.items():
            if history.get(name) == st.session_state.history.get(name):
                draft.findings.pop(name, None)
                draft.questions[name] = question
                if name in previous.issues:
                    draft.issues[name] = previous.issues[name]
    calls = st.session_state.get("gemini_calls", [])
    if calls and calls[-1]["Request"] == "Assessment" and calls[-1]["Status"] == "Success":
        calls[-1]["Clarifications"] = len(draft.questions)
    st.session_state.update(draft=draft, history=history, approved=False,
                            revision=st.session_state.revision + 1)
    st.rerun()


def show_assessment(audit):
    state = st.session_state
    if state.get("audit") != audit:
        state.update(audit=audit, report_id=None, draft=None, approved=False, history={},
                     revision=state.get("revision", 0) + 1)

    st.caption("Generation sends checklist answers, notes, written photo evidence and follow-ups to Google Gemini. Only approved reports are saved locally.")
    if st.button("Generate Audit Assessment", type="primary", disabled=state.draft is not None):
        missing = audit.missing_fields()
        if missing:
            st.warning("Please complete the following fields — " + ", ".join(missing))
        else:
            generate(audit, {})
    if not state.draft:
        return

    draft = state.draft
    if state.approved:
        st.success(f"Approved and saved as report #{state.report_id}. Editing the form requires fresh approval.")
        show_report(state.report_id, "current")
        return

    findings = build_findings(audit, draft)
    unanswered = sum(not state.get(f"reply_{state.revision}_{name}", "").strip() for name in draft.questions)
    st.subheader("Assessment summary")
    st.html(summary(findings, unanswered, False))
    st.text(f"{audit.consultant} · {audit.audit_date} · {audit.location}")
    if state.history:
        with st.expander("Clarification history"):
            for name, replies in state.history.items():
                for reply in replies:
                    if reply.get("heading"):
                        st.caption(reply["heading"])
                        st.text(reply["explanation"])
                    st.text(f"{name} — {reply['question']}")
                    st.text(reply["answer"])

    with st.expander("Visit analytics and timeline"):
        dashboard(findings, audit.answers, draft.questions)
    st.markdown("#### Supported findings")
    if not draft.findings:
        st.caption("No supported findings. This does not certify compliance.")
    for item in findings:
        name = item["category"]
        st.html(finding_html(item, audit.answers[name].observations, state.history.get(name, [])))

    if draft.questions:
        st.markdown("#### Uncertain items")
        st.caption("Regenerate after answering so Gemini can review your replies before approval. Original entries stay in place.")
        history = deepcopy(state.history)
        for name, question in draft.questions.items():
            kind, explanation = draft.issues.get(name, ("insufficient", STANDARDS[name]["rule"]))
            title = HEADINGS[kind]
            with st.container(border=True):
                if kind == "conflict":
                    st.warning(title)
                else:
                    st.markdown(f"**{title}**")
                answer = audit.answers[name]
                st.markdown(f"**{name}** · Original checklist response · {answer.response}")
                st.caption("Original observation")
                st.text(answer.observations or "No observation provided.")
                if audit.photo_description:
                    with st.expander("Written photo description"):
                        st.text(audit.photo_description)
                st.caption("Why clarification is needed")
                st.text(explanation)
                st.text(question)
                reply = st.text_area(f"{name} clarification", key=f"reply_{state.revision}_{name}", max_chars=1500)
                if reply.strip():
                    history.setdefault(name, []).append({
                        "issue": kind, "heading": title, "explanation": explanation,
                        "question": question, "answer": reply.strip(),
                    })
        if st.button("Regenerate assessment", disabled=history == state.history):
            generate(audit, history)
    else:
        confirmed = st.checkbox("I have checked the evidence and approve this assessment as the named consultant.",
                                key=f"confirm_{state.revision}")
        if st.button("Finalize assessment", disabled=not confirmed, type="primary") and confirmed:
            try:
                state.report_id = report_store.approve(audit, draft, state.history, findings)
            except (sqlite3.Error, ValueError):
                st.error("Approval was not saved. Check local database access and try again.")
                return
            state.approved = True
            st.rerun()
        st.caption("Edit the original entries to discard this assessment and start a new review.")


def show_report(number, context):
    try:
        record = report_store.load(number)
        content = report_html(record, number)
    except (sqlite3.Error, ValueError, KeyError, TypeError):
        st.error("This approved report could not be opened. Check the local database.")
        return
    st.download_button("Download approved report (PDF)", render_pdf(record, number),
                       file_name=filename(record, number), mime="application/pdf",
                       key=f"{context}_{number}", on_click="ignore")
    st.html(content)
    if context == "history":
        with st.expander("Report analytics and timeline"):
            dashboard(record["findings"], record["answers"])


def audit_history():
    heading("Audit history", "Select an approved demonstration audit to review evidence or download a PDF.")
    try:
        rows = report_store.reports()
    except sqlite3.Error:
        st.warning("Audit history unavailable. Check local database access.")
        return
    if not rows:
        empty_state("history", "No approved reports yet", "Finalize an assessment in Field Visit to save your first report.")
        return
    labels = {number: f"#{number} · {visit} · {name} · Approved {local_time(timestamp)}"
              for number, visit, name, timestamp in rows}
    number = st.selectbox("Approved reports", list(labels), format_func=labels.get,
                          index=None, placeholder="Select a previous report")
    if number is not None:
        show_report(number, "history")
    else:
        st.markdown("#### Recent approvals")
        st.dataframe([{"Report": f"#{n}", "Visit date": visit, "Consultant": name,
                       "Approved": local_time(timestamp)} for n, visit, name, timestamp in rows[:5]],
                     hide_index=True, width="stretch")
