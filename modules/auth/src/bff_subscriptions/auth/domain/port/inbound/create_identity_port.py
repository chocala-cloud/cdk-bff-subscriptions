from dataclasses import dataclass
from typing import Protocol

from bff_subscriptions.auth.domain.model.identity import Identity


@dataclass(frozen=True, slots=True)
class CreateIdentityInputValue:
    subject: str
    username: str
    email: str
    email_verified: bool


class CreateIdentityPort(Protocol):
    def handle(self, create_identity_input_value: CreateIdentityInputValue) -> Identity: ...
