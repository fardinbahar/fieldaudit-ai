"""Exercise approved reports in a temporary database, never the real history."""
import sqlite3
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from app_test_utils import signed_in_app

import report_store
from assessment import Draft
from audit import Audit, Answer
from reports import build_findings, report_html, summary
from standards import CHECKLIST, PRIORITY, STANDARDS


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("report_store.DB", Path(folder) / "history.sqlite3"))
        self.audit = Audit("Test <script>", date(2026, 12, 31), "Club", "Test address",
                           {k: Answer("Non-Compliant", k + " note") for k in CHECKLIST}, "Photo note")
        self.draft = Draft({k: {"Observation": k + " note"} for k in CHECKLIST}, {})
        self.items = build_findings(self.audit, self.draft)

    def test_snapshot(self):
        self.assertEqual(tuple(i["severity"] for i in self.items), PRIORITY)
        self.assertIn("Jan 07, 2027", self.items[2]["deadline"])
        self.assertIn("end of the shift", self.items[3]["deadline"])
        panel = summary(self.items, 2, False)
        for level in PRIORITY:
            self.assertIn(level + " · 1", panel)
        self.assertIn("Unanswered questions · 2", panel)
        history = {"Safety": [{"question": "Which route?", "answer": "Test route"}]}
        number = report_store.approve(self.audit, self.draft, history, self.items)
        self.audit.answers["Safety"].observations = "Edited"
        with patch.dict(STANDARDS["Safety"], rule="New rule"):
            record = report_store.load(number)
            html = report_html(record, number)
        self.assertNotIn("New rule", html)
        self.assertNotIn("Edited", html)
        self.assertNotIn("<script>", html)
        for value in ["Test route", "Safety note", "Photo note", "Test &lt;script&gt;", "Approved at",
                      STANDARDS["Safety"]["rule"], STANDARDS["Safety"]["action"]]:
            self.assertIn(value, html)
        self.assertNotIn("reviews", record)
        self.assertEqual(len(report_store.reports()), 1)
        app = signed_in_app(self)
        app.selectbox[0].select(number).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("download_button")), 1)

    def test_unresolved(self):
        self.draft.questions["Safety"] = "Where?"
        with self.assertRaises(ValueError):
            report_store.approve(self.audit, self.draft, {}, self.items)
        self.assertFalse(report_store.reports())

    @patch("review_ui.assess", return_value=Draft({}, {}))
    def test_approval_retry_and_edit(self, api):
        app = signed_in_app(self)
        app.text_input[0].set_value("Test")
        for radio in app.radio:
            radio.set_value("Compliant")
        app.button[0].click().run()
        app.checkbox[0].check().run()
        def finalize():
            next(b for b in app.button if b.label == "Finalize assessment").click().run()
        with patch("report_store.approve", side_effect=sqlite3.OperationalError()):
            finalize()
            self.assertTrue(app.error)
            self.assertFalse(app.session_state["approved"])
        finalize()
        self.assertTrue(app.success)
        self.assertEqual(len(app.get("download_button")), 1)
        app.text_area[0].set_value("New observation").run()
        self.assertFalse(app.get("download_button"))
        app.button[0].click().run()
        self.assertFalse(app.checkbox[0].value)
        self.assertEqual(len(report_store.reports()), 1)
        app.checkbox[0].check().run()
        finalize()
        self.assertEqual(len(report_store.reports()), 2)
        self.assertEqual(report_store.load(1)["answers"]["Cleanliness"]["observations"], "")
        self.assertEqual(report_store.load(2)["answers"]["Cleanliness"]["observations"], "New observation")
        self.assertFalse(app.exception)

    def test_pdf_downloads(self):
        from io import BytesIO
        from pypdf import PdfReader
        from review_ui import show_report
        from pdf_report import DISCLAIMER

        self.audit.location = "Wolf Creek Golf Club"
        note = "\n".join(f"Observation {i:04d} — fictional detail" for i in range(115))
        self.audit.answers["Safety"].observations = note
        self.items[0]["evidence"]["Observation"] = note
        self.audit.photo_description = "x" * 1300 + " END PHOTO"
        history = {"Safety": [{"question": "Where?", "answer": "Test route"}]}
        number = report_store.approve(self.audit, self.draft, history, self.items)
        for context in ("current", "history"):
            with patch("review_ui.st.download_button") as button, patch("review_ui.st.html"):
                show_report(number, context)
            args, kwargs = button.call_args
            self.assertEqual(kwargs["mime"], "application/pdf")
            self.assertEqual(kwargs["file_name"], "Wolf-Creek-Golf-Club-Report-1-2026-12-31.pdf")
            pdf = PdfReader(BytesIO(args[1]), strict=True)
            self.assertGreater(len(pdf.pages), 3)
            pages = [p.extract_text() for p in pdf.pages]
            for i, text in enumerate(pages, 1):
                self.assertIn(f"Page {i}", text)
                self.assertIn("Report #1", text)
            content = " ".join(" ".join(pages).split())
            for value in [DISCLAIMER, "Test <script>", "Approved at", "Test route", "Where?", "END PHOTO"]:
                self.assertIn(value, content)
            for item in self.items:
                for key in ["category", "standard", "severity", "action", "deadline"]:
                    self.assertIn(item[key], content)
            for line in note.splitlines():
                self.assertEqual(content.count(line), 2)
