from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Identity:
    identity_id: str
    person_id: str | None


@dataclass(frozen=True, slots=True)
class IdTokenClaims:
    subject: str
    username: str | None
