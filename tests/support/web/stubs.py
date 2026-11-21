import json
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import cast

from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.web.domain.model.errors import IdentityNotFoundError, InternalServerError, LoginRejectedError, SessionNotFoundError
from bff_subscriptions.web.domain.model.identity import Identity, IdTokenClaims
from bff_subscriptions.web.domain.model.login_screen import LoginScreen
from bff_subscriptions.web.domain.model.login_state import LoginState
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.model.token import TokenSet
from bff_subscriptions.web.domain.port.inbound.authorize_session_port import AuthorizeSessionInputValue, AuthorizeSessionPort
from bff_subscriptions.web.domain.port.inbound.complete_login_port import CompleteLoginInputValue, CompleteLoginOutputValue, CompleteLoginPort
from bff_subscriptions.web.domain.port.inbound.get_identity_port import GetIdentityInputValue, GetIdentityOutputValue, GetIdentityPort
from bff_subscriptions.web.domain.port.inbound.get_session_port import GetSessionInputValue, GetSessionPort
from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutInputValue, LogoutPort
from bff_subscriptions.web.domain.port.inbound.refresh_session_port import RefreshSessionInputValue, RefreshSessionOutputValue, RefreshSessionPort
from bff_subscriptions.web.domain.port.inbound.start_login_port import StartLoginInputValue, StartLoginOutputValue, StartLoginPort
from bff_subscriptions.web.domain.port.outbound.authorization_server_client import AuthorizationServerClient
from bff_subscriptions.web.domain.port.outbound.encryption_client import EncryptionClient
from bff_subscriptions.web.domain.port.outbound.identity_client import IdentityClient
from bff_subscriptions.web.domain.port.outbound.login_state_encryption_client import LoginStateEncryptionClient
from bff_subscriptions.web.domain.port.outbound.session_repository import SessionRepository

NOW = datetime(2026, 10, 28, 9, 0, tzinfo=UTC)


def create_session(
    *,
    session_id: str | None = "session-1",
    identity_id: str = "identity-ana",
    person_id: str | None = "person-ana",
    encrypted_refresh_token: str = "encrypted",  # noqa: S107  # a placeholder ciphertext, not a secret
) -> Session:
    return Session(
        session_id=session_id,
        identity_id=identity_id,
        person_id=person_id,
        encrypted_refresh_token=encrypted_refresh_token,
        revalidated_at=NOW,
        last_seen_at=NOW,
        expires_at=NOW + timedelta(days=30),
        created_at=NOW,
        updated_at=NOW,
    )


SESSION = create_session()


class LoginStateEncryptionClientStub(LoginStateEncryptionClient):
    def encrypt_login_state(self, login_state: LoginState) -> str:
        fields = [login_state.state, login_state.code_verifier, login_state.return_to, login_state.redirect_uri, login_state.issued_at.isoformat()]
        return f"login-state:{json.dumps(fields)}"

    def decrypt_login_state(self, encrypted: str) -> LoginState:
        state, code_verifier, return_to, redirect_uri, issued_at = json.loads(_decrypt(encrypted, "login-state"))
        return LoginState(
            state=state, code_verifier=code_verifier, return_to=return_to, redirect_uri=redirect_uri, issued_at=datetime.fromisoformat(issued_at)
        )


class EncryptionClientStub(EncryptionClient):
    def encrypt_refresh_token(self, refresh_token: str) -> str:
        return f"refresh-token:{refresh_token}"

    def decrypt_refresh_token(self, encrypted: str) -> str:
        return _decrypt(encrypted, "refresh-token")


def _decrypt(encrypted: str, purpose: str) -> str:
    encrypted_purpose, _, payload = encrypted.partition(":")
    if encrypted_purpose != purpose:
        raise InternalServerError(encrypted)
    return payload


@dataclass
class SessionRepositoryStub(SessionRepository):
    sessions: dict[str, Session] = field(default_factory=dict)
    updated: list[Session] = field(default_factory=list)

    created: int = 0

    def create(self, session: Session) -> str:
        self.created += 1
        session_id = f"new-session-{self.created}"
        self.sessions[session_id] = replace(session, session_id=session_id)
        return session_id

    def find(self, session_id: str) -> Session | None:
        return self.sessions.get(session_id)

    def update(self, session: Session) -> Session:
        session_id = session.session_id or ""
        stored = self.sessions.get(session_id)
        if stored is None or stored.updated_at != session.updated_at:
            raise InternalServerError("the session changed after it was read")
        self.updated.append(session)
        self.sessions[session_id] = session
        return session

    def delete(self, session_id: str) -> None:
        self.sessions.pop(session_id, None)


@dataclass
class AuthorizationServerClientStub(AuthorizationServerClient):
    tokens: TokenSet = field(default_factory=lambda: TokenSet(id_token="id-token", refresh_token="refresh-token"))
    claims: IdTokenClaims = field(
        default_factory=lambda: IdTokenClaims(subject="sub-ana", username="ana", email="ana@example.com", email_verified=True)
    )
    rejects: bool = False
    screens: list[LoginScreen] = field(default_factory=list)
    redirect_uris: list[str] = field(default_factory=list)
    exchanged: list[tuple[str, str, str]] = field(default_factory=list)
    refreshed: list[str] = field(default_factory=list)
    claimed: list[str] = field(default_factory=list)

    def build_authorization_url(self, state: str, code_challenge: str, screen: LoginScreen, redirect_uri: str) -> str:
        self.screens.append(screen)
        self.redirect_uris.append(redirect_uri)
        return f"https://auth.test/oauth2/authorize?state={state}&code_challenge={code_challenge}"

    def build_logout_url(self, logout_uri: str) -> str:
        return f"https://auth.test/logout?logout_uri={logout_uri}"

    def exchange_code(self, code: str, code_verifier: str, redirect_uri: str) -> TokenSet:
        self.exchanged.append((code, code_verifier, redirect_uri))
        if self.rejects:
            raise InternalServerError(code)
        return self.tokens

    def refresh(self, refresh_token: str) -> TokenSet:
        self.refreshed.append(refresh_token)
        if self.rejects:
            raise InternalServerError(refresh_token)
        return self.tokens

    def get_token_claims(self, id_token: str) -> IdTokenClaims:
        self.claimed.append(id_token)
        return self.claims


@dataclass
class IdentityClientStub(IdentityClient):
    by_subject: dict[str, Identity] = field(default_factory=dict)
    created: list[IdTokenClaims] = field(default_factory=list)
    email_updates: list[IdTokenClaims] = field(default_factory=list)

    def find_by_subject(self, subject: str) -> Identity | None:
        return self.by_subject.get(subject)

    def find_by_identity_id(self, identity_id: str) -> Identity | None:
        return next((identity for identity in self.by_subject.values() if identity.identity_id == identity_id), None)

    def create(self, claims: IdTokenClaims) -> Identity:
        self.created.append(claims)
        return Identity(identity_id="identity-new", person_id=None, email=claims.email)

    def update_email(self, claims: IdTokenClaims) -> None:
        self.email_updates.append(claims)


@dataclass
class AuthorizeSessionPortStub(AuthorizeSessionPort):
    session: Session = SESSION
    missing: bool = False
    received: list[AuthorizeSessionInputValue] = field(default_factory=list)

    def handle(self, authorize_session_input_value: AuthorizeSessionInputValue) -> Session:
        self.received.append(authorize_session_input_value)
        if self.missing:
            raise SessionNotFoundError
        return self.session


@dataclass
class StartLoginPortStub(StartLoginPort):
    received: list[StartLoginInputValue] = field(default_factory=list)

    def handle(self, start_login_input_value: StartLoginInputValue) -> StartLoginOutputValue:
        self.received.append(start_login_input_value)
        return StartLoginOutputValue(authorization_url="https://auth.test/oauth2/authorize?state=s", encrypted_login_state="encrypted-login-state")


@dataclass
class CompleteLoginPortStub(CompleteLoginPort):
    rejects: bool = False
    received: list[CompleteLoginInputValue] = field(default_factory=list)

    def handle(self, complete_login_input_value: CompleteLoginInputValue) -> CompleteLoginOutputValue:
        self.received.append(complete_login_input_value)
        if self.rejects:
            raise LoginRejectedError("rejected")
        return CompleteLoginOutputValue(session_id="session-1", max_age=2592000, return_to="/invite/abc")


@dataclass
class GetSessionPortStub(GetSessionPort):
    missing: bool = False
    received: list[GetSessionInputValue] = field(default_factory=list)

    def handle(self, get_session_input_value: GetSessionInputValue) -> Session:
        self.received.append(get_session_input_value)
        if self.missing:
            raise SessionNotFoundError
        return SESSION


@dataclass
class GetIdentityPortStub(GetIdentityPort):
    missing: bool = False
    received: list[GetIdentityInputValue] = field(default_factory=list)

    def handle(self, get_identity_input_value: GetIdentityInputValue) -> GetIdentityOutputValue:
        self.received.append(get_identity_input_value)
        if self.missing:
            raise IdentityNotFoundError("no identity")
        return GetIdentityOutputValue(identity_id="identity-ana", person_id="person-ana", email="ana@example.com")


@dataclass
class RefreshSessionPortStub(RefreshSessionPort):
    missing: bool = False
    received: list[RefreshSessionInputValue] = field(default_factory=list)

    def handle(self, refresh_session_input_value: RefreshSessionInputValue) -> RefreshSessionOutputValue:
        self.received.append(refresh_session_input_value)
        if self.missing:
            raise SessionNotFoundError
        return RefreshSessionOutputValue(session_id="session-2", max_age=2588400, session=SESSION)


@dataclass
class LogoutPortStub(LogoutPort):
    received: list[LogoutInputValue] = field(default_factory=list)

    def handle(self, logout_input_value: LogoutInputValue) -> str:
        self.received.append(logout_input_value)
        return "https://auth.test/logout?client_id=client-1"


@dataclass(frozen=True)
class _LambdaContextStub:
    function_name: str = "bff-subscriptions-authentication-login-function-development"
    memory_limit_in_mb: int = 512
    invoked_function_arn: str = "arn:aws:lambda:eu-west-1:111111111111:function:bff-subscriptions-authentication-login-function-development"
    aws_request_id: str = "00000000-0000-0000-0000-000000000000"


def create_lambda_context() -> LambdaContext:
    return cast(LambdaContext, _LambdaContextStub())
