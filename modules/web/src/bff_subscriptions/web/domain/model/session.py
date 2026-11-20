from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    session_id: str | None = field(default=None, repr=False)
    identity_id: str
    person_id: str | None
    encrypted_refresh_token: str = field(repr=False)
    revalidated_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    created_at: datetime | None = None
    updated_at: datetime | None = None
