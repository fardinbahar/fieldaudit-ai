"""Synthetic offline tests. No API calls."""
import unittest
from datetime import date
from unittest.mock import patch

from app_test_utils import signed_in_app

from assessment import AssessmentError, Decision, Draft, Review, assess, validate
from audit import Answer, Audit


class AssessmentTests(unittest.TestCase):
    @patch("settings.dotenv_values", return_value={"GEMINI_API_KEY": "fake", "GEMINI_MODEL": "test-model"})
    @patch("gemini_client.requests.post")
    def test_gemini(self, post, config):
        audit = Audit("Private", date.today(), "", "", {"Operations": Answer("Unsure", "")}, "")
        question = "Was the check-in desk staffed?"
        review = Review(decisions=[Decision(category="Operations", status="uncertain", issue="insufficient", explanation="Missing staffing detail", resolution="",
                                            evidence="", question=question)])
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"candidates": [{
            "finishReason": "STOP", "content": {"parts": [{"text": review.model_dump_json()}]}
        }]}
        self.assertEqual(assess(audit, {}).questions, {"Operations": question})
        self.assertIn("test-model:generateContent", post.call_args.args[0])
        self.assertNotIn("Private", str(post.call_args.kwargs["json"]))
        post.return_value.status_code = 429
        with self.assertRaisesRegex(AssessmentError, "quota"):
            assess(audit, {})
        self.assertEqual(post.call_count, 2)

    def test_evidence(self):
        audit = Audit("Test", date.today(), "", "", {"Signage": Answer("Non-Compliant", "")},
                      "The entrance sign is faded.")
        item = Decision(category="Signage", status="supported", issue="none", explanation="", resolution="", evidence="missing sign", question="")
        review = Review(decisions=[item])
        self.assertIn("Signage", validate(review, audit, {}).questions)
        item.evidence = "sign is faded"
        self.assertEqual(validate(review, audit, {}).findings["Signage"]["Written photo description"],
                         audit.photo_description)
        audit.answers["Signage"].response = "Compliant"
        self.assertIn("Signage", validate(review, audit, {}).questions)
        with self.assertRaises(AssessmentError):
            validate(Review(decisions=[]), audit, {})

    @patch("review_ui.assess")
    def test_review(self, api):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("report_store.DB", Path(folder) / "test.sqlite3"))
        note = "The entrance sign is faded."
        api.side_effect = [Draft({}, {"Signage": "Can guests read it?"}),
                           AssessmentError("Test failure"),
                           Draft({"Signage": {"Observation": note}}, {})]
        app = signed_in_app(self)
        app.button[0].click().run()
        self.assertTrue(app.warning)
        app.text_input[0].set_value("Test")
        for radio in app.radio:
            radio.set_value("Non-Compliant" if radio.key == "Signage" else "Compliant")
        app.text_area(key="notes_Signage").set_value(note)
        app.button[0].click().run()
        self.assertFalse(app.checkbox)
        app.text_area[-1].set_value("No, the lettering is illegible.").run()
        next(b for b in app.button if b.label == "Regenerate assessment").click().run()
        self.assertTrue(app.error)
        self.assertTrue(app.text_area[-1].value)
        next(b for b in app.button if b.label == "Regenerate assessment").click().run()
        self.assertEqual(app.text_area(key="notes_Signage").value, note)
        self.assertTrue(next(b for b in app.button if b.label == "Finalize assessment").disabled)
        app.checkbox[0].check().run()
        next(b for b in app.button if b.label == "Finalize assessment").click().run()
        self.assertTrue(app.success)
        app.text_area(key="notes_Signage").set_value("Edited").run()
        self.assertFalse(app.success)
        self.assertFalse(app.session_state["approved"])
        self.assertEqual(api.call_count, 3)
        self.assertFalse(app.exception)
