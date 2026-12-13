"""One structured request per draft. Only consultant text can become evidence."""

from dataclasses import asdict, dataclass, field
from typing import Literal

from pydantic import BaseModel

from audit import Audit
from prompts import INSTRUCTIONS
from standards import STANDARDS

from gemini_client import GeminiError as AssessmentError, generate


class Decision(BaseModel):
    category: str
    status: Literal["supported", "uncertain", "clear"]
    evidence: str
    question: str
    issue: Literal["none", "conflict", "insufficient", "ambiguous"]
    explanation: str
    resolution: str


class Review(BaseModel):
    decisions: list[Decision]


@dataclass
class Draft:
    findings: dict[str, dict[str, str]]
    questions: dict[str, str]
    excerpts: dict[str, str] = field(default_factory=dict)
    issues: dict[str, tuple[str, str]] = field(default_factory=dict)


def validate(review: Review, audit: Audit, history: dict) -> Draft:
    if sorted(d.category for d in review.decisions) != sorted(audit.answers):
        raise AssessmentError("The model returned an incomplete checklist. Please retry.")
    draft = Draft({}, {})
    for item in review.decisions:
        name = item.category
        answer = audit.answers[name]
        replies = history.get(name, [])
        sources = {"Observation": answer.observations, "Written photo description": audit.photo_description}
        for i, reply in enumerate(replies, 1):
            sources[f"Clarification {i}"] = reply["answer"]

        # An arbitrary reply is not sufficient to lift a previous question.
        passage = item.resolution.strip()
        resolved = bool(replies and passage and passage in replies[-1]["answer"])
        decisive = (item.issue == "none" and not item.question.strip()
                    and (not replies or resolved))
        if (decisive and item.status == "clear" and not item.evidence.strip()
                and (answer.response == "Compliant" or resolved)):
            continue

        quote = item.evidence.strip()
        matches = {label: value for label, value in sources.items() if quote and quote in value}
        if (decisive and item.status == "supported" and matches
                and (answer.response == "Non-Compliant" or resolved)):
            draft.excerpts[name] = quote
            draft.findings[name] = matches
            continue

        kind = item.issue
        if kind == "none":
            if item.status == "supported" and answer.response == "Compliant" and matches:
                kind = "conflict"
            elif replies:
                kind = replies[-1].get("issue", "insufficient")
            else:
                kind = "insufficient"
        rule = STANDARDS[name]["rule"]
        fallback = {
            "conflict": f"The recorded condition and checklist selection disagree about this standard: {rule}",
            "ambiguous": f"The observation is unclear about this standard: {rule}",
            "insufficient": f"More direct evidence is needed to assess this standard: {rule}",
        }
        draft.issues[name] = (kind, item.explanation.strip() or fallback[kind])
        draft.questions[name] = item.question.strip() or (
            f"During your visit, was this requirement met? “{rule}” "
            "Describe the condition you personally observed and correct any inaccurate entry."
        )
    return draft


def assess(audit: Audit, history: dict) -> Draft:
    payload = {
        "rules": {name: standard["rule"] for name, standard in STANDARDS.items()},
        "answers": {name: asdict(answer) for name, answer in audit.answers.items()},
        "photo_description": audit.photo_description,
        "clarifications": history,
    }
    review = generate(INSTRUCTIONS, payload, Review)
    return validate(review, audit, history)
