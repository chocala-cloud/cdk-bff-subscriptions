from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime

from bff_subscriptions.web.common.util.usecase.clock import get_utc_now
from bff_subscriptions.web.domain.model.errors import InternalServerError, SessionNotFoundError
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.model.session_policy import LAST_SEEN_WRITE_INTERVAL, SESSION_REVALIDATION_INTERVAL
from bff_subscriptions.web.domain.port.inbound.authorize_session_port import AuthorizeSessionInputValue, AuthorizeSessionPort
from bff_subscriptions.web.domain.port.outbound.authorization_server_client import AuthorizationServerClient
from bff_subscriptions.web.domain.port.outbound.encryption_client import EncryptionClient
from bff_subscriptions.web.domain.port.outbound.identity_client import IdentityClient
from bff_subscriptions.web.domain.port.outbound.session_repository import SessionRepository
from bff_subscriptions.web.domain.service.session_service import SessionService


@dataclass(frozen=True, slots=True)
class AuthorizeSessionUseCase(AuthorizeSessionPort):
    session_repository: SessionRepository
    encryption_client: EncryptionClient
    authorization_server_client: AuthorizationServerClient
    identity_client: IdentityClient
    session_service: SessionService = field(default_factory=SessionService)
    clock: Callable[[], datetime] = get_utc_now

    def handle(self, authorize_session_input_value: AuthorizeSessionInputValue) -> Session:
        now = self.clock()
        session_id = authorize_session_input_value.session_id
        session = self.session_repository.find(session_id)
        if session is None:
            raise SessionNotFoundError
        if not self.session_service.is_valid(session, now):
            raise SessionNotFoundError

        revalidation_due = now >= session.revalidated_at + SESSION_REVALIDATION_INTERVAL
        last_seen_due = now >= session.last_seen_at + LAST_SEEN_WRITE_INTERVAL
        if not revalidation_due and not last_seen_due:
            return session

        if revalidation_due:
            session = self._revalidate(session_id, session, now)
        if last_seen_due:
            session = replace(session, last_seen_at=now)
        return self._update(session)

    def _revalidate(self, session_id: str, session: Session, now: datetime) -> Session:
        refresh_token = self.encryption_client.decrypt_refresh_token(session.encrypted_refresh_token)
        try:
            tokens = self.authorization_server_client.refresh(refresh_token)
        except InternalServerError as error:
            self.session_repository.delete(session_id)
            raise SessionNotFoundError from error

        claims = self.authorization_server_client.get_token_claims(tokens.id_token)
        identity = self.identity_client.find_by_identity_id(session.identity_id)
        if identity is None:
            self.session_repository.delete(session_id)
            raise SessionNotFoundError
        self.identity_client.update_email(claims)
        return replace(session, person_id=identity.person_id, revalidated_at=now)

    def _update(self, session: Session) -> Session:
        try:
            return self.session_repository.update(session)
        except InternalServerError:
            return session
