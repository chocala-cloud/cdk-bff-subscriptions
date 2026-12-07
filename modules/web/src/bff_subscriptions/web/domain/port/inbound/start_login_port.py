from dataclasses import dataclass
from typing import Protocol

from bff_subscriptions.web.domain.model.login_screen import LoginScreen


@dataclass(frozen=True, slots=True)
class StartLoginInputValue:
    return_to: str | None
    screen: LoginScreen
    forwarded_host_name: str | None


@dataclass(frozen=True, slots=True)
class StartLoginOutputValue:
    authorization_url: str
    encrypted_login_state: str


class StartLoginPort(Protocol):
    def handle(self, start_login_input_value: StartLoginInputValue) -> StartLoginOutputValue: ...
