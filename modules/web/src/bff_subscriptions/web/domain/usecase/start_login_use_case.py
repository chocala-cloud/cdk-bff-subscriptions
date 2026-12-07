import base64
import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import urlsplit

from bff_subscriptions.web.common.util.usecase.clock import get_utc_now
from bff_subscriptions.web.domain.model.login_state import LoginState
from bff_subscriptions.web.domain.port.inbound.start_login_port import StartLoginInputValue, StartLoginOutputValue, StartLoginPort
from bff_subscriptions.web.domain.port.outbound.authorization_server_client import AuthorizationServerClient
from bff_subscriptions.web.domain.port.outbound.login_state_encryption_client import LoginStateEncryptionClient

_DEFAULT_RETURN_TO = "/"


@dataclass(frozen=True, slots=True)
class StartLoginUseCase(StartLoginPort):
    login_state_encryption_client: LoginStateEncryptionClient
    authorization_server_client: AuthorizationServerClient
    redirect_uri: str
    extra_redirect_uris: tuple[str, ...] = ()
    clock: Callable[[], datetime] = get_utc_now

    def handle(self, start_login_input_value: StartLoginInputValue) -> StartLoginOutputValue:
        login_state = LoginState(
            state=secrets.token_urlsafe(32),
            code_verifier=secrets.token_urlsafe(64),
            return_to=_to_safe_return_to(start_login_input_value.return_to),
            redirect_uri=self._choose_redirect_uri(start_login_input_value.forwarded_host_name),
            issued_at=self.clock(),
        )
        code_challenge = _build_code_challenge(login_state.code_verifier)

        authorization_url = self.authorization_server_client.build_authorization_url(
            login_state.state, code_challenge, start_login_input_value.screen, login_state.redirect_uri
        )
        encrypted_login_state = self.login_state_encryption_client.encrypt_login_state(login_state)

        return StartLoginOutputValue(authorization_url=authorization_url, encrypted_login_state=encrypted_login_state)

    def _choose_redirect_uri(self, forwarded_host_name: str | None) -> str:
        for redirect_uri in self.extra_redirect_uris:
            if urlsplit(redirect_uri).hostname == forwarded_host_name:
                return redirect_uri
        return self.redirect_uri


def _build_code_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def _to_safe_return_to(return_to: str | None) -> str:
    if return_to is None or not _is_same_origin_path(return_to):
        return _DEFAULT_RETURN_TO
    return return_to


def _is_same_origin_path(path: str) -> bool:
    if not path.startswith("/") or path.startswith("//"):
        return False
    # Browsers drop tabs and newlines from URLs: "/\t/evil.com" would become "//evil.com"
    return "\\" not in path and all(character >= " " for character in path)
