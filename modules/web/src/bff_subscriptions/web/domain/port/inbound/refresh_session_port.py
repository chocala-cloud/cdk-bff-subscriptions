from dataclasses import dataclass, field
from typing import Protocol

from bff_subscriptions.web.domain.model.session import Session


@dataclass(frozen=True, slots=True)
class RefreshSessionInputValue:
    session_id: str = field(repr=False)


@dataclass(frozen=True, slots=True)
class RefreshSessionOutputValue:
    session_id: str = field(repr=False)
    max_age: int
    session: Session


class RefreshSessionPort(Protocol):
    def handle(self, refresh_session_input_value: RefreshSessionInputValue) -> RefreshSessionOutputValue: ...
