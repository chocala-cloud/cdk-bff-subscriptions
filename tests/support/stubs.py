import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import cast

from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.domain.model.errors import InternalServerError
from bff_subscriptions.domain.model.login_state import LoginState
from bff_subscriptions.domain.model.session import Session
from bff_subscriptions.domain.port.inbound.start_login_port import StartLoginInputValue, StartLoginOutputValue, StartLoginPort
from bff_subscriptions.domain.port.outbound.authorization_server import AuthorizationServer
from bff_subscriptions.domain.port.outbound.encryption_client import EncryptionClient

NOW = datetime(2026, 10, 28, 9, 0, tzinfo=UTC)


def create_session(
    *,
    session_id_hash: str = "hash-1",
    identity_id: str = "identity-ana",
    person_id: str | None = "person-ana",
    encrypted_refresh_token: str = "encrypted",  # noqa: S107  # a placeholder ciphertext, not a secret
) -> Session:
    return Session(
        session_id_hash=session_id_hash,
        identity_id=identity_id,
        person_id=person_id,
        encrypted_refresh_token=encrypted_refresh_token,
        created_at=NOW,
        updated_at=NOW,
        last_seen_at=NOW,
        expires_at=NOW + timedelta(days=30),
    )


class EncryptionClientStub(EncryptionClient):
    def encrypt_login_state(self, login_state: LoginState) -> str:
        fields = [login_state.state, login_state.code_verifier, login_state.return_to, login_state.issued_at.isoformat()]
        return f"login-state:{json.dumps(fields)}"

    def decrypt_login_state(self, encrypted: str) -> LoginState:
        state, code_verifier, return_to, issued_at = json.loads(_decrypt(encrypted, "login-state"))
        return LoginState(state=state, code_verifier=code_verifier, return_to=return_to, issued_at=datetime.fromisoformat(issued_at))

    def encrypt_refresh_token(self, refresh_token: str) -> str:
        return f"refresh-token:{refresh_token}"

    def decrypt_refresh_token(self, encrypted: str) -> str:
        return _decrypt(encrypted, "refresh-token")


def _decrypt(encrypted: str, purpose: str) -> str:
    encrypted_purpose, _, payload = encrypted.partition(":")
    if encrypted_purpose != purpose:
        raise InternalServerError(encrypted)
    return payload


class AuthorizationServerStub(AuthorizationServer):
    def build_authorization_url(self, state: str, code_challenge: str) -> str:
        return f"https://auth.test/oauth2/authorize?state={state}&code_challenge={code_challenge}"

    def build_logout_url(self) -> str:
        return "https://auth.test/logout"


@dataclass
class StartLoginPortStub(StartLoginPort):
    received: list[StartLoginInputValue] = field(default_factory=list)

    def handle(self, start_login_input_value: StartLoginInputValue) -> StartLoginOutputValue:
        self.received.append(start_login_input_value)
        return StartLoginOutputValue(authorization_url="https://auth.test/oauth2/authorize?state=s", encrypted_login_state="encrypted-login-state")


@dataclass(frozen=True)
class _LambdaContextStub:
    function_name: str = "bff-subscriptions-authentication-login-function-development"
    memory_limit_in_mb: int = 512
    invoked_function_arn: str = "arn:aws:lambda:eu-west-1:111111111111:function:bff-subscriptions-authentication-login-function-development"
    aws_request_id: str = "00000000-0000-0000-0000-000000000000"


def create_lambda_context() -> LambdaContext:
    return cast(LambdaContext, _LambdaContextStub())
