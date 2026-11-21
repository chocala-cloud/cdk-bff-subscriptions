import hmac
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from bff_subscriptions.web.common.util.usecase.clock import get_utc_now
from bff_subscriptions.web.domain.model.errors import InternalServerError, LoginRejectedError
from bff_subscriptions.web.domain.model.identity import Identity, IdTokenClaims
from bff_subscriptions.web.domain.model.login_state import LoginState
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.model.session_policy import LOGIN_STATE_LIFETIME, SESSION_ABSOLUTE_LIFETIME
from bff_subscriptions.web.domain.model.token import TokenSet
from bff_subscriptions.web.domain.port.inbound.complete_login_port import CompleteLoginInputValue, CompleteLoginOutputValue, CompleteLoginPort
from bff_subscriptions.web.domain.port.outbound.authorization_server_client import AuthorizationServerClient
from bff_subscriptions.web.domain.port.outbound.encryption_client import EncryptionClient
from bff_subscriptions.web.domain.port.outbound.identity_client import IdentityClient
from bff_subscriptions.web.domain.port.outbound.login_state_encryption_client import LoginStateEncryptionClient
from bff_subscriptions.web.domain.port.outbound.session_repository import SessionRepository


@dataclass(frozen=True, slots=True)
class CompleteLoginUseCase(CompleteLoginPort):
    login_state_encryption_client: LoginStateEncryptionClient
    encryption_client: EncryptionClient
    authorization_server_client: AuthorizationServerClient
    identity_client: IdentityClient
    session_repository: SessionRepository
    clock: Callable[[], datetime] = get_utc_now

    def handle(self, complete_login_input_value: CompleteLoginInputValue) -> CompleteLoginOutputValue:
        now = self.clock()
        login_state = self._decrypt_login_state(complete_login_input_value.encrypted_login_state)
        self._validate_login_state(complete_login_input_value.state, login_state, now)

        tokens = self._exchange_code(complete_login_input_value.code, login_state.code_verifier, login_state.redirect_uri)
        identity = self._ensure_identity(self.authorization_server_client.get_token_claims(tokens.id_token))

        session = Session(
            identity_id=identity.identity_id,
            person_id=identity.person_id,
            encrypted_refresh_token=self.encryption_client.encrypt_refresh_token(tokens.refresh_token),
            revalidated_at=now,
            last_seen_at=now,
            expires_at=now + SESSION_ABSOLUTE_LIFETIME,
        )
        session_id = self.session_repository.create(session)

        max_age = int((session.expires_at - now).total_seconds())
        return CompleteLoginOutputValue(session_id=session_id, max_age=max_age, return_to=login_state.return_to)

    def _ensure_identity(self, claims: IdTokenClaims) -> Identity:
        identity = self.identity_client.find_by_subject(claims.subject)
        if identity is None:
            return self.identity_client.create(claims)
        self.identity_client.update_email(claims)
        return identity

    def _decrypt_login_state(self, encrypted_login_state: str) -> LoginState:
        try:
            return self.login_state_encryption_client.decrypt_login_state(encrypted_login_state)
        except InternalServerError as error:
            raise LoginRejectedError("login cookie cannot be decrypted") from error

    def _exchange_code(self, code: str, code_verifier: str, redirect_uri: str) -> TokenSet:
        try:
            return self.authorization_server_client.exchange_code(code, code_verifier, redirect_uri)
        except InternalServerError as error:
            raise LoginRejectedError("Cognito rejected the authorization code") from error

    def _validate_login_state(self, input_state: str, login_state: LoginState, date_at: datetime) -> None:
        if not hmac.compare_digest(login_state.state.encode(), input_state.encode()):
            raise LoginRejectedError("state does not match the login cookie")
        if date_at >= login_state.issued_at + LOGIN_STATE_LIFETIME:
            raise LoginRejectedError("login state expired")
