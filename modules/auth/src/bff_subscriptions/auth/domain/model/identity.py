from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Identity:
    identity_id: str
    person_id: str | None
