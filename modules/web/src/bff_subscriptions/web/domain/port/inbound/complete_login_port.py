from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class CompleteLoginInputValue:
    code: str = field(repr=False)
    state: str
    encrypted_login_state: str


@dataclass(frozen=True, slots=True)
class CompleteLoginOutputValue:
    session_id: str = field(repr=False)
    max_age: int
    return_to: str


class CompleteLoginPort(Protocol):
    def handle(self, complete_login_input_value: CompleteLoginInputValue) -> CompleteLoginOutputValue: ...
