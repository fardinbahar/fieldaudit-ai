"""Offline management checks with fictional records and a temporary database."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app_test_utils import signed_in_app

import report_store as store
from assessment import Draft, Decision, Review
from analytics_ui import risk_levels
from audit import Answer, Audit
from reports import build_findings, report_html
from standards import ADDRESS, LOCATION, CHECKLIST
from test_feedback import fictional_place


class PlatformTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("report_store.DB", Path(folder) / "demo.db"))
        self.audit = Audit("Tester", date.today(), LOCATION, ADDRESS,
                           {name: Answer("Compliant", "") for name in CHECKLIST}, "")
        self.audit.answers["Safety"] = Answer("Non-Compliant", "Boxes blocked the exit.")
        self.draft = Draft({"Safety": {"Observation": "Boxes blocked the exit."}}, {})
        self.items = build_findings(self.audit, self.draft)

    def save(self):
        return store.approve(self.audit, self.draft, {}, self.items)

    def test_tracking_and_history(self):
        number = self.save()
        before = store.load(number)
        with self.assertRaises(ValueError):
            store.update_action(number, "Safety", "Completed", "")
        with self.assertRaises(ValueError):
            store.verify_action(number, "Safety", "Test", "", "")
        store.update_action(number, "Safety", "Completed", "Removed")
        store.verify_action(number, "Safety", "Test", "Removed", store.action_states(number)["Safety"]["updated_at"])
        self.assertTrue(store.action_states(number)["Safety"]["verified_at"])
        store.update_action(number, "Safety", "In Progress", "Reopened")
        self.assertFalse(store.action_states(number)["Safety"]["verified_at"])
        self.assertEqual(store.load(number), before)
        self.assertIn("Why this finding was generated", report_html(before, number))
        self.assertEqual(store.trend_rows("Another location", ADDRESS), [])
        self.assertEqual(risk_levels(self.items, CHECKLIST, ["Signage"]),
                         dict(Cleanliness="No finding", Safety="Critical", Signage="Needs review", Operations="No finding"))

    @patch("gemini_client.requests.post")
    def test_actions_in_app(self, post):
        n = self.save()
        app = signed_in_app(self)
        self.assertTrue(any("two approved" in s for s in app.info.values))
        self.save()
        app.run()
        self.assertTrue(any("2 of 2" in s for s in app.text.values))
        next(b for b in app.selectbox if b.label=="Action plan").select(n).run()
        def click(label):
            next(b for b in app.button if b.label==label).click().run()
            self.assertFalse(app.exception)
        app.selectbox(key=f"action_{n}_Safety_status").select("Completed")
        app.text_area(key=f"action_{n}_Safety_notes").set_value("Boxes removed")
        click("Save action")
        app.text_input(key=f"action_{n}_Safety_who").set_value("Test")
        app.checkbox(key=f"action_{n}_Safety_checked").check()
        click("Verify resolution")
        self.assertEqual(store.action_states(n)["Safety"]["verifier"], "Test")
        post.assert_not_called()

    @patch("settings.dotenv_values", return_value={"GEMINI_API_KEY":"test"})
    @patch("gemini_client.requests.post")
    def test_monitor(self, post, config):
        review = Review(decisions=[Decision(category=name, status="uncertain",
                        evidence="", question="Which condition?", issue="ambiguous",
                        explanation="Unclear", resolution="") for name in CHECKLIST])
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"modelVersion":"test-model",
            "usageMetadata":{"promptTokenCount":101,"candidatesTokenCount":37},
            "candidates":[{"finishReason":"STOP","content":{"parts":[{"text":review.model_dump_json()}]}}]}
        app = signed_in_app(self)
        app.text_input[0].set_value("Tester")
        for radio in app.radio:
            radio.set_value("Unsure")
        app.button[0].click().run()
        self.assertFalse(app.exception)
        event, = app.session_state["gemini_calls"]
        self.assertEqual(event["Model"],"test-model")
        self.assertEqual(event["Input tokens"],101)
        self.assertEqual(event["Output tokens"],37)
        self.assertEqual(event["Clarifications"],4)
        self.assertGreaterEqual(event["Seconds"],0)
        post.assert_called_once()

    @patch("feedback_ui.fetch_place")
    def test_summary(self, fetch):
        place = fictional_place()
        place.update(rating=4.3, userRatingCount=123, reviewSummary={
            "text":{"text":"Synthetic summary"}, "disclosureText":{"text":"Synthetic disclosure"},
            "flagContentUri":"https://example.org/flag","reviewsUri":"https://example.org/reviews"})
        fetch.return_value = place
        app = signed_in_app(self)
        def load():
            next(b for b in app.button if b.label=="Load Google Maps reviews").click().run()
            self.assertFalse(app.exception)
        load()
        self.assertIn("Synthetic summary",app.text.values)
        self.assertIn("Synthetic disclosure",app.text.values)
        self.assertIn("123",[m.value for m in app.metric])
        del place["reviewSummary"]["reviewsUri"]
        load()
        self.assertNotIn("Synthetic summary",app.text.values)
