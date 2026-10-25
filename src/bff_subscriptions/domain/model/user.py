from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class User:
    username: str
    email: str | None = None
    first_name: str | None = None
    last_name: str | None = None
