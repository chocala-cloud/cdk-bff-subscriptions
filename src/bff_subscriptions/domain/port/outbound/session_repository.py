from typing import Protocol

from bff_subscriptions.domain.model.session import Session


class SessionRepository(Protocol):
    def create(self, session: Session) -> str: ...

    def find(self, session_id: str) -> Session | None: ...

    def delete(self, session_id: str) -> None: ...
