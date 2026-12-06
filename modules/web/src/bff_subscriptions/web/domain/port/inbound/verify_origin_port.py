from dataclasses import dataclass, field
from typing import Protocol

from bff_subscriptions.web.domain.model.origin_verify import OriginCheck


@dataclass(frozen=True, slots=True)
class VerifyOriginInputValue:
    origin_header: str | None = field(repr=False)


class VerifyOriginPort(Protocol):
    def handle(self, verify_origin_input_value: VerifyOriginInputValue) -> OriginCheck: ...
