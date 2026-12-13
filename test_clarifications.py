"""Fictional clarification cases. No provider requests or production records."""
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from app_test_utils import signed_in_app

from assessment import Decision, Review, validate
from audit import Answer, Audit
from standards import CHECKLIST
import report_store


def decision(name, status="clear", issue="none", **fields):
    values = dict(question="", explanation="", resolution="", evidence="")
    return Decision(category=name, status=status, issue=issue, **(values | fields))


class Clarifications(TestCase):
    def test_conflict_guard_across_categories(self):
        for name in CHECKLIST:
            with self.subTest(category=name):
                answer = Answer("Compliant", "Fictional observation")
                audit = Audit("Test", date.today(), "", "", {name: answer}, "")
                item = decision(name, "supported", evidence=answer.observations)
                review = Review(decisions=[item])
                draft = validate(review, audit, {})
                self.assertEqual(draft.issues[name][0], "conflict")
                self.assertFalse(draft.findings)
                history = {name: [{"answer": "Unsure", "issue": "conflict"}]}
                item.resolution = "Invented correction"
                self.assertIn(name, validate(review, audit, history).questions)
                item.status = "clear"
                item.evidence = ""
                self.assertIn(name, validate(review, audit, history).questions)
                self.assertEqual(answer.response, "Compliant")

    @patch("assessment.generate")
    def test_partial_then_complete(self, generate):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(patch("report_store.DB", Path(folder) / "test.db"))
        note = "Boxes blocked the exit."
        reply = "I selected Compliant by mistake. Boxes blocked the exit."
        explanation = "Compliant indicates a clear exit, but the observation describes boxes blocking it."
        question = "Did the boxes block the exit during your visit?"
        initial = Review(decisions=[
            decision("Safety", "uncertain", "conflict", explanation=explanation, question=question),
            decision("Cleanliness", "uncertain", "insufficient", question="What litter did you see?"),
            decision("Operations", "uncertain", "ambiguous", question="Was a staff member present?"),
            decision("Signage")])
        clean = "I saw litter on the clubhouse floor."
        staffed = "The desk was staffed."
        partial = Review(decisions=[
            decision("Safety"), decision("Signage"),
            decision("Cleanliness", "supported", evidence=clean, resolution=clean),
            decision("Operations", resolution=staffed)])
        final = partial.model_copy(deep=True)
        final.decisions[0] = decision("Safety", "supported", evidence=note, resolution=reply)
        generate.side_effect = [initial, partial, final]
        app = signed_in_app(self)
        app.text_input[0].set_value("Test")
        for radio in app.radio:
            radio.set_value("Non-Compliant" if radio.key == "Cleanliness" else "Compliant")
        app.text_area(key="notes_Safety").set_value(note)
        app.text_area(key="notes_Operations").set_value("Desk looked quiet.")
        app.button[0].click().run()
        self.assertIn("Conflicting information detected.", app.warning.values)
        for title in ("Insufficient evidence", "Ambiguous observation"):
            self.assertIn(title, " ".join(app.markdown.values))
        for text in (note, explanation, question):
            self.assertIn(text, app.text.values)
        def respond(answers):
            for area in app.text_area:
                if area.label in answers:
                    area.set_value(answers[area.label])
            app.run()
            next(b for b in app.button if b.label == "Regenerate assessment").click().run()
        respond({"Cleanliness clarification": clean, "Operations clarification": staffed})
        self.assertFalse(app.checkbox)
        self.assertIn(question, app.text.values)
        respond({"Safety clarification": reply})
        self.assertEqual(app.radio(key="Safety").value, "Compliant")
        app.checkbox[0].check().run()
        next(b for b in app.button if b.label == "Finalize assessment").click().run()
        self.assertFalse(app.exception)
        saved = report_store.load(1)
        self.assertEqual(saved["answers"]["Safety"], {"response": "Compliant", "observations": note})
        detail = saved["clarifications"]["Safety"][0]
        self.assertEqual(detail["answer"], reply)
        self.assertEqual(detail["explanation"], explanation)
        self.assertEqual(detail["question"], question)
