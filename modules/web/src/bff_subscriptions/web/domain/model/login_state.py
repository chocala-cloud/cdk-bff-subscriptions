from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True, slots=True)
class LoginState:
    state: str
    code_verifier: str = field(repr=False)
    return_to: str
    redirect_uri: str
    issued_at: datetime
