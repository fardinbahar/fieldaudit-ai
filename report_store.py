"""Append-only approved snapshots. Only consultant audit fields enter this module."""
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

DB = Path(__file__).with_name("audits.sqlite3")


def connect():
    db = sqlite3.connect(DB)
    db.execute("""CREATE TABLE IF NOT EXISTS approved_reports (
        id INTEGER PRIMARY KEY, consultant TEXT NOT NULL, visit TEXT NOT NULL,
        approved_at TEXT NOT NULL, snapshot TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS action_state (
        report_id INTEGER REFERENCES approved_reports(id), category TEXT, status TEXT NOT NULL,
        notes TEXT, updated_at TEXT, verifier TEXT, verified_at TEXT, PRIMARY KEY(report_id, category))""")
    return db


def approve(audit, draft, history, findings):
    if audit.missing_fields() or draft.questions:
        raise ValueError("Resolve all open items before approval.")
    record = asdict(audit)
    record.update(audit_date=audit.audit_date.isoformat(), clarifications=history,
                  findings=findings, approved_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    with closing(connect()) as db, db:
        cursor = db.execute(
            "INSERT INTO approved_reports(consultant,visit,approved_at,snapshot) VALUES(?,?,?,?)",
            (audit.consultant, record["audit_date"], record["approved_at"], json.dumps(record)))
        return cursor.lastrowid


def reports():
    with closing(connect()) as db:
        return db.execute("SELECT id, visit, consultant, approved_at FROM approved_reports ORDER BY id DESC").fetchall()


def load(report_id):
    with closing(connect()) as db:
        row = db.execute("SELECT snapshot FROM approved_reports WHERE id=?", (report_id,)).fetchone()
    if not row:
        raise ValueError("Report unavailable")
    return json.loads(row[0])


def trend_rows(location, address):
    """Read only the identifiers and findings for the current demo property."""
    with closing(connect()) as db:
        rows = db.execute("""
            SELECT id, visit, json_extract(snapshot,'$.findings')
            FROM approved_reports WHERE json_extract(snapshot,'$.location')=?
            AND json_extract(snapshot,'$.address')=? ORDER BY visit, id
        """, (location, address))
        return [(number, visit, json.loads(items)) for number, visit, items in rows]


STATUSES = ("Pending", "In Progress", "Completed")


def action_states(number):
    with closing(connect()) as db:
        db.row_factory = sqlite3.Row
        return {row["category"]: dict(row) for row in db.execute(
            "SELECT * FROM action_state WHERE report_id=?", (number,))}


def update_action(number, category, status, notes):
    if status not in STATUSES or category not in {i["category"] for i in load(number)["findings"]}:
        raise ValueError("Select an action from this approved report.")
    if status == "Completed" and not notes.strip():
        raise ValueError("Enter completion notes before marking the action completed.")
    stamp = datetime.now(timezone.utc).isoformat()
    with closing(connect()) as db, db:
        db.execute("""INSERT OR REPLACE INTO action_state
            (report_id, category, status, notes, updated_at, verifier, verified_at)
            VALUES (?,?,?,?,?,?,?)""",
            (number, category, status, notes.strip(), stamp, "", None))


def verify_action(number, category, reviewer, saved_notes, saved_timestamp):
    """Only verify the exact completion record inspected by the consultant."""
    if not reviewer.strip():
        raise ValueError("Enter your name to verify the work.")
    with closing(connect()) as db, db:
        cursor = db.execute("""UPDATE action_state SET verifier=?, verified_at=?
            WHERE report_id=? AND category=? AND notes=? AND updated_at=?
            AND status='Completed' AND verified_at IS NULL""",
            (reviewer.strip(), datetime.now(timezone.utc).isoformat(timespec="seconds"),
             number, category, saved_notes, saved_timestamp))
        if cursor.rowcount != 1:
            raise ValueError("The saved action changed. Review its current status before verifying.")
