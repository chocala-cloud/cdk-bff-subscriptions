from dataclasses import dataclass
from typing import Protocol

from bff_subscriptions.auth.domain.model.identity import Identity


@dataclass(frozen=True, slots=True)
class GetIdentityInputValue:
    identity_id: str


class GetIdentityPort(Protocol):
    def handle(self, get_identity_input_value: GetIdentityInputValue) -> Identity | None: ...
