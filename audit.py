"""Consultant input only. Future assessment services can consume this record."""

from dataclasses import dataclass
from datetime import date


@dataclass
class Answer:
    response: str | None
    observations: str


@dataclass
class Audit:
    consultant: str
    audit_date: date | None
    location: str
    address: str
    answers: dict[str, Answer]
    photo_description: str

    def missing_fields(self) -> list[str]:
        missing = []
        if not self.consultant.strip():
            missing.append("consultant name")
        if not self.audit_date:
            missing.append("audit date")
        missing.extend(name for name, answer in self.answers.items() if not answer.response)
        return missing
