"""Fictional survey, quote validation and feedback isolation tests."""
from datetime import date
from unittest import TestCase
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from review_analysis import Analysis, Citation, Pattern, Sentiment, analyze, read_surveys, related_reports
from standards import STANDARDS
from test_feedback import fictional_place


class SurveyTests(TestCase):
    def test_window_duplicates_and_schema(self):
        csv = b"""date,rating,text
2024-02-28,1,Too old
2024-02-29,5,Good but the signs were faded
2024-05-03,4,Good but the signs were faded
2024-05-31,4,Helpful team
2024-06-01,2,Future
"""
        result = read_surveys(csv, date(2024, 5, 31))
        self.assertEqual(list(result), ["3", "5"])
        self.assertEqual(result["3"]["rating"], 5)
        with self.assertRaises(ValueError):
            read_surveys(b"date,rating,text,email\n")
        with self.assertRaises(ValueError):
            read_surveys(b"date,rating,text\n2024-05-10,6,no")
        with self.assertRaises(ValueError):
            analyze({})

    @patch("review_analysis.generate")
    def test_only_distinct_verified_sources(self, generate):
        entries = {"1": {"rating": 5, "text": "Good but faded signs"},
                   "2": {"rating": 4, "text": "Excellent staff"}}
        ref = Citation(review_id="1", quote="faded signs")
        generate.return_value = Analysis(
            sentiments=[Sentiment(review_id="1", tone="mixed"), Sentiment(review_id="2", tone="positive")],
            patterns=[Pattern(category="Signage", complaint="Faded signs", citations=[
                ref, ref, Citation(review_id="2", quote="Excellent staff"), Citation(review_id="3", quote="bad")]),
                Pattern(category="Safety", complaint="Invented", citations=[Citation(review_id="1", quote="blocked")])])
        result = analyze(entries)
        self.assertEqual(len(result.patterns), 1)
        self.assertEqual(result.patterns[0].citations, [ref])
        self.assertEqual(related_reports("Signage", [(1, "test", [{"category":"Signage","standard":"Different rule"}])]), [])

    @patch("report_store.reports", return_value=[])
    @patch("report_store.trend_rows")
    @patch("feedback_ui.fetch_place")
    @patch("review_analysis.generate")
    def test_survey_ui(self, generate, places, rows, reports):
        rows.return_value = [(18, "2026-01-01", [{"category":"Signage",
            "standard":STANDARDS["Signage"]["rule"], "evidence":{"Observation":"Private audit"}}])]
        # Only the feedback panel is needed for this isolation check.
        places.return_value = fictional_place()
        generate.return_value = Analysis(
            sentiments=[Sentiment(review_id=str(i), tone="mixed") for i in range(2,5)],
            patterns=[Pattern(category="Signage",complaint="Hard to read",
                citations=[Citation(review_id="2",quote="faded signs"), Citation(review_id="3",quote="illegible signs")]),
                Pattern(category="Cleanliness",complaint="Litter",
                citations=[Citation(review_id="4",quote="litter")])])
        app = AppTest.from_string("""
from feedback_ui import show_feedback
from report_store import trend_rows
from standards import ADDRESS, LOCATION
show_feedback(trend_rows(LOCATION, ADDRESS))
""").run()
        def click(prefix):
            next(b for b in app.button if b.label.startswith(prefix)).click().run()
            self.assertFalse(app.exception)
        click("Load Google")
        self.assertIn("Fictional test feedback", app.text.values)
        day = date.today().isoformat()
        raw = f"date,rating,text\n{day},5,Good but faded signs\n{day},4,Nice but illegible signs\n{day},5,Great but litter\n"
        app.get("file_uploader")[0].upload("survey.csv",raw.encode(),"text/csv").run()
        self.assertTrue(next(b for b in app.button if b.label.startswith("Analyze 3")).disabled)
        generate.assert_not_called()
        app.checkbox[0].check().run()
        click("Analyze 3")
        generate.assert_called_once()
        self.assertNotIn("Fictional test feedback", str(generate.call_args))
        self.assertNotIn("Private audit", str(generate.call_args))
        self.assertTrue(any("Possible overlap" in s and "#18" in s for s in app.text.values))
        self.assertIn("Hard to read",app.text.values)
        self.assertIn("Litter",app.text.values)
