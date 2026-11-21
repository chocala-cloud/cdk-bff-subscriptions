from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Identity:
    identity_id: str
    person_id: str | None
    email: str | None


@dataclass(frozen=True, slots=True)
class IdTokenClaims:
    subject: str
    username: str
    email: str
    email_verified: bool
