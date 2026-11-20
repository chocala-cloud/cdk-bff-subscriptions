from dataclasses import dataclass, field
from typing import Protocol

from bff_subscriptions.web.domain.model.session import Session


@dataclass(frozen=True, slots=True)
class AuthorizeSessionInputValue:
    session_id: str = field(repr=False)


class AuthorizeSessionPort(Protocol):
    def handle(self, authorize_session_input_value: AuthorizeSessionInputValue) -> Session: ...
