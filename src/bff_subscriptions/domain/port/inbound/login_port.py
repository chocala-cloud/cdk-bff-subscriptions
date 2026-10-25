from dataclasses import dataclass
from typing import Protocol

from bff_subscriptions.domain.model.user import User


@dataclass(frozen=True, slots=True)
class LoginInputValue:
    username: str
    password: str


class LoginPort(Protocol):
    def handle(self, login_input_value: LoginInputValue) -> User:
        """Login"""
        ...
