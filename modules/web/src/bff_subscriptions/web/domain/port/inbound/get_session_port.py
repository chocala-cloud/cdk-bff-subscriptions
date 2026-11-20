from dataclasses import dataclass, field
from typing import Protocol

from bff_subscriptions.web.domain.model.session import Session


@dataclass(frozen=True, slots=True)
class GetSessionInputValue:
    session_id: str = field(repr=False)


class GetSessionPort(Protocol):
    def handle(self, get_session_input_value: GetSessionInputValue) -> Session: ...
