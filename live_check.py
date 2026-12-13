"""Optional synthetic smoke test. Each run uses one Gemini generation."""
from datetime import date

from assessment import AssessmentError, assess
from audit import Answer, Audit
from standards import CHECKLIST


if __name__ == "__main__":
    answers = {name: Answer("Compliant", "") for name in CHECKLIST}
    answers["Signage"] = Answer("Non-Compliant", "The directional sign at the test entrance is unreadable.")
    answers["Operations"] = Answer("Unsure", "")
    audit = Audit("Test", date.today(), "Test", "", answers, "")
    try:
        draft = assess(audit, {})
    except AssessmentError as error:
        raise SystemExit(str(error))
    print("Supported:", list(draft.findings), "Clarification:", list(draft.questions))
    if set(draft.findings) != {"Signage"} or set(draft.questions) != {"Operations"}:
        raise SystemExit("Unexpected classification. Review the model and prompt.")
