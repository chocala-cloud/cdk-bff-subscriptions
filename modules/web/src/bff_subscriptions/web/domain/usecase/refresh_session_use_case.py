from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime

from bff_subscriptions.web.common.util.usecase.clock import get_utc_now
from bff_subscriptions.web.domain.model.errors import InternalServerError, SessionNotFoundError
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.model.token import TokenSet
from bff_subscriptions.web.domain.port.inbound.refresh_session_port import RefreshSessionInputValue, RefreshSessionOutputValue, RefreshSessionPort
from bff_subscriptions.web.domain.port.outbound.authorization_server_client import AuthorizationServerClient
from bff_subscriptions.web.domain.port.outbound.encryption_client import EncryptionClient
from bff_subscriptions.web.domain.port.outbound.identity_client import IdentityClient
from bff_subscriptions.web.domain.port.outbound.session_repository import SessionRepository
from bff_subscriptions.web.domain.service.session_service import SessionService


@dataclass(frozen=True, slots=True)
class RefreshSessionUseCase(RefreshSessionPort):
    session_repository: SessionRepository
    encryption_client: EncryptionClient
    authorization_server_client: AuthorizationServerClient
    identity_client: IdentityClient
    session_service: SessionService = field(default_factory=SessionService)
    clock: Callable[[], datetime] = get_utc_now

    def handle(self, refresh_session_input_value: RefreshSessionInputValue) -> RefreshSessionOutputValue:
        now = self.clock()
        old_session_id = refresh_session_input_value.session_id
        session = self.session_repository.find(old_session_id)
        if session is None:
            raise SessionNotFoundError
        if not self.session_service.is_valid(session, now):
            raise SessionNotFoundError

        tokens = self._refresh(old_session_id, session)
        claims = self.authorization_server_client.get_token_claims(tokens.id_token)
        identity = self.identity_client.find_by_identity_id(session.identity_id)
        if identity is None:
            self.session_repository.delete(old_session_id)
            raise SessionNotFoundError
        self.identity_client.update_email(claims)

        rotated_session = replace(
            session,
            session_id=None,
            person_id=identity.person_id,
            encrypted_refresh_token=self.encryption_client.encrypt_refresh_token(tokens.refresh_token),
            revalidated_at=now,
            last_seen_at=now,
            created_at=None,
            updated_at=None,
        )
        new_session_id = self.session_repository.create(rotated_session)
        self.session_repository.delete(old_session_id)

        max_age = int((rotated_session.expires_at - now).total_seconds())
        return RefreshSessionOutputValue(session_id=new_session_id, max_age=max_age, session=rotated_session)

    def _refresh(self, session_id: str, session: Session) -> TokenSet:
        refresh_token = self.encryption_client.decrypt_refresh_token(session.encrypted_refresh_token)
        try:
            return self.authorization_server_client.refresh(refresh_token)
        except InternalServerError as error:
            self.session_repository.delete(session_id)
            raise SessionNotFoundError from error
