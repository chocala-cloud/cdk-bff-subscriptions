import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime

from bff_subscriptions.domain.model.session import Session
from bff_subscriptions.domain.model.session_policy import SESSION_IDLE_TIMEOUT


@dataclass(frozen=True, slots=True)
class SessionService:
    def create_id(self) -> str:
        return secrets.token_urlsafe(32)

    def hash_id(self, session_id: str) -> str:
        return hashlib.sha256(session_id.encode()).hexdigest()

    def is_valid(self, session: Session, now: datetime) -> bool:
        return now < session.expires_at and now < session.last_seen_at + SESSION_IDLE_TIMEOUT
