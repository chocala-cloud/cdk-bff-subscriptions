from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class StartLoginInputValue:
    return_to: str | None


@dataclass(frozen=True, slots=True)
class StartLoginOutputValue:
    authorization_url: str
    encrypted_login_state: str


class StartLoginPort(Protocol):
    def handle(self, start_login_input_value: StartLoginInputValue) -> StartLoginOutputValue: ...
