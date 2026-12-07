from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Identity:
    identity_id: str
    subject: str
    person_id: str | None
    email: str | None
    email_verified: bool | None
