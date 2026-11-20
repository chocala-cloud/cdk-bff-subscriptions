from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

from bff_subscriptions.web.common.util.usecase.clock import get_utc_now
from bff_subscriptions.web.domain.model.errors import SessionNotFoundError
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.port.inbound.get_session_port import GetSessionInputValue, GetSessionPort
from bff_subscriptions.web.domain.port.outbound.session_repository import SessionRepository
from bff_subscriptions.web.domain.service.session_service import SessionService


@dataclass(frozen=True, slots=True)
class GetSessionUseCase(GetSessionPort):
    session_repository: SessionRepository
    session_service: SessionService = field(default_factory=SessionService)
    clock: Callable[[], datetime] = get_utc_now

    def handle(self, get_session_input_value: GetSessionInputValue) -> Session:
        session_id = get_session_input_value.session_id
        session = self.session_repository.find(session_id)
        if session is None:
            raise SessionNotFoundError
        if not self.session_service.is_valid(session, self.clock()):
            raise SessionNotFoundError
        return session
