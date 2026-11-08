from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Session:
    session_id_hash: str
    identity_id: str
    person_id: str | None
    encrypted_refresh_token: str = field(repr=False)
    created_at: datetime
    updated_at: datetime
    last_seen_at: datetime
    expires_at: datetime
