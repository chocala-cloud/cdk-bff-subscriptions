from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class UpdateIdentityEmailInputValue:
    subject: str
    email: str
    email_verified: bool


class UpdateIdentityEmailPort(Protocol):
    def handle(self, update_identity_email_input_value: UpdateIdentityEmailInputValue) -> None: ...
