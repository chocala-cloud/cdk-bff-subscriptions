from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True, slots=True)
class LogoutInputValue:
    session_id: str | None = field(repr=False)
    forwarded_host_name: str | None


class LogoutPort(Protocol):
    def handle(self, logout_input_value: LogoutInputValue) -> str: ...
