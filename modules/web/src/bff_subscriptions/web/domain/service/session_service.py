from dataclasses import dataclass
from datetime import datetime

from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.model.session_policy import SESSION_IDLE_TIMEOUT


@dataclass(frozen=True, slots=True)
class SessionService:
    def is_valid(self, session: Session, now: datetime) -> bool:
        return now < session.expires_at and now < session.last_seen_at + SESSION_IDLE_TIMEOUT
