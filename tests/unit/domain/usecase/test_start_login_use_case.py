import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest

from bff_subscriptions.domain.model.login_state import LoginState
from bff_subscriptions.domain.port.inbound.start_login_port import StartLoginInputValue
from bff_subscriptions.domain.usecase.start_login_use_case import StartLoginUseCase
from tests.support.stubs import NOW, AuthorizationServerClientStub, EncryptionClientStub

pytestmark = pytest.mark.unit


def _start(return_to: str | None) -> tuple[LoginState, dict[str, list[str]]]:
    started = StartLoginUseCase(
        encryption_client=EncryptionClientStub(), authorization_server_client=AuthorizationServerClientStub(), clock=lambda: NOW
    ).handle(StartLoginInputValue(return_to=return_to))
    login_state = EncryptionClientStub().decrypt_login_state(started.encrypted_login_state)
    return login_state, parse_qs(urlsplit(started.authorization_url).query)


def test_authorization_url_carries_the_state_and_the_s256_challenge_of_the_encrypted_verifier() -> None:
    login_state, query = _start("/invite/abc")

    # RFC 7636 §4.2: BASE64URL(SHA256(verifier)) without padding
    digest = hashlib.sha256(login_state.code_verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    assert query == {"state": [login_state.state], "code_challenge": [challenge]}


def test_code_verifier_length_is_within_the_rfc_range() -> None:
    login_state, _ = _start("/invite/abc")

    assert 43 <= len(login_state.code_verifier) <= 128


def test_login_state_keeps_a_same_origin_return_to_and_the_time() -> None:
    login_state, _ = _start("/invite/abc?tab=1")

    assert (login_state.return_to, login_state.issued_at) == ("/invite/abc?tab=1", NOW)


@pytest.mark.parametrize(
    "return_to",
    [None, "", "dashboard", "//evil.com", "https://evil.com", "/\\evil.com", "/\t/evil.com", "/\n/evil.com"],
    ids=["missing", "empty", "relative", "protocol-relative", "absolute", "backslash", "tab", "newline"],
)
def test_unsafe_return_to_falls_back_to_the_root(return_to: str | None) -> None:
    login_state, _ = _start(return_to)

    assert login_state.return_to == "/"
