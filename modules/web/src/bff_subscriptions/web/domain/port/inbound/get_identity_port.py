from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class GetIdentityInputValue:
    identity_id: str


@dataclass(frozen=True, slots=True)
class GetIdentityOutputValue:
    identity_id: str
    person_id: str | None
    email: str


class GetIdentityPort(Protocol):
    def handle(self, get_identity_input_value: GetIdentityInputValue) -> GetIdentityOutputValue: ...
