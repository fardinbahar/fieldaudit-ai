"""Follow-up is deliberately separate from immutable approval snapshots."""
from datetime import datetime
from html import escape

import streamlit as st
from ui import heading, empty_state, metrics
import report_store as store
from reports import badge, local_time
from standards import PRIORITY, STANDARDS


def due_order(item):
    date = item.get("due_date")
    if not date:
        try:
            date = datetime.strptime(item["deadline"].split(" · ")[-1], "%b %d, %Y").date().isoformat()
        except ValueError:
            date = "9999-12-31"
    return date, PRIORITY.index(item["severity"])


def timeline(items, states=None):
    if not items:
        return
    st.markdown("#### Corrective action timeline")
    st.caption("Suggested deadlines run from the visit date. Review any immediate steps in each action.")
    immediate, temporary, later = [], [], []
    # Use a stored step or a literal excerpt of the approved legacy action.
    for item in items:
        step = item.get("initial_step") or STANDARDS.get(item["category"], {}).get("initial_step")
        if step and step in item["action"] and not (states or {}).get(item["category"], {}).get("verified_at"):
            temporary.append(f'<div class="milestone"><b>At the visit · {escape(item["category"])}</b><p>{escape(step)}</p></div>')
    for item in sorted(items, key=due_order):
        name = item["category"]
        status = ""
        if states is not None:
            state = states.get(name, {})
            status = " · " + state.get("status", "Pending")
            if state.get("verified_at"):
                status += " · Verified"
        group = immediate if item["deadline"].startswith("Immediately") else later
        group.append(f"""<div class="milestone"><b>{escape(item['deadline'])}</b>
        <div>{badge(item['severity'])} <strong>{escape(name)}</strong>{escape(status)}</div>
        <p>{escape(item['action'])}</p></div>""")
    rows = immediate + temporary + later
    st.html('<div class="schedule">' + "".join(rows) + '</div>')


def tracker(rows):
    heading("Corrective actions", "Track resolution separately from approved reports. Verification is a named attestation without identity authentication.")
    labels = {n: f"Report #{n} · {visit} · {len(items)} actions" for n, visit, items in reversed(rows) if items}
    if not labels:
        empty_state("task_alt", "No actions to track", "Action plans appear here once a consultant approves an audit with findings.")
        return
    number = st.selectbox("Action plan", list(labels), format_func=labels.get, index=None,
                          placeholder="Choose an approved audit")
    plan = number or next(iter(labels))
    states = store.action_states(plan)
    items = next(items for n, _, items in rows if n == plan)
    if not number:
        st.markdown(f"#### Latest plan · Report #{plan}")
    progress = [states.get(item["category"], {}) for item in items]
    metrics([(status, sum(row.get("status", "Pending") == status for row in progress))
             for status in store.STATUSES] +
            [("Verified", sum(bool(row.get("verified_at")) for row in progress))])
    if not number:
        timeline(items, states)
        return
    with st.expander("View timeline"):
        timeline(items, states)
    for item in sorted(items, key=due_order):
        name = item["category"]
        state = states.get(name, {})
        status = state.get("status", "Pending")
        key = f"action_{number}_{name}"
        with st.expander(f"{name} · {status} · {item['deadline']}"):
            st.text(item["action"])
            if state.get("verified_at"):
                st.text(f"Verified by {state['verifier']} · {local_time(state['verified_at'])}")
            elif status == "Completed":
                st.caption("Awaiting consultant verification")
            with st.form(key):
                new = st.selectbox("Status", store.STATUSES, index=store.STATUSES.index(status), key=key+"_status")
                notes = st.text_area("Completion notes", value=state.get("notes", ""), key=key+"_notes")
                st.caption("Saving edits clears any prior verification.")
                if st.form_submit_button("Save action"):
                    try:
                        store.update_action(number, name, new, notes)
                        st.rerun()
                    except ValueError as error:
                        st.warning(str(error))
            if status == "Completed" and not state.get("verified_at"):
                st.text("Saved completion notes · " + state["notes"])
                with st.form(key+"_verify"+state["updated_at"], clear_on_submit=True):
                    who = st.text_input("Verifying consultant", key=key+"_who")
                    checked = st.checkbox("I inspected the completed work and verified resolution.", key=key+"_checked")
                    if st.form_submit_button("Verify resolution"):
                        if checked and who.strip():
                            try:
                                store.verify_action(number, name, who, state["notes"], state["updated_at"])
                                st.rerun()
                            except ValueError as error:
                                st.warning(str(error))
                        else:
                            st.warning("Enter your name and confirm that you checked the work.")
