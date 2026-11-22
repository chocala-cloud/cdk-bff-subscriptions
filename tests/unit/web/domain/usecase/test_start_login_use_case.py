import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest

from bff_subscriptions.web.domain.model.login_screen import LoginScreen
from bff_subscriptions.web.domain.model.login_state import LoginState
from bff_subscriptions.web.domain.port.inbound.start_login_port import StartLoginInputValue
from bff_subscriptions.web.domain.usecase.start_login_use_case import StartLoginUseCase
from tests.support.factory.session import NOW
from tests.support.web.stubs import AuthorizationServerClientStub, LoginStateEncryptionClientStub

pytestmark = pytest.mark.unit

_APP_CALLBACK = "https://app.test/api/auth/callback"
_LOCAL_CALLBACK = "https://localhost:3001/api/auth/callback"


def _start(return_to: str | None) -> tuple[LoginState, dict[str, list[str]]]:
    started = StartLoginUseCase(
        login_state_encryption_client=LoginStateEncryptionClientStub(),
        authorization_server_client=AuthorizationServerClientStub(),
        redirect_uri=_APP_CALLBACK,
        clock=lambda: NOW,
    ).handle(StartLoginInputValue(return_to=return_to, screen=LoginScreen.SIGN_IN, forwarded_host_name=None))
    login_state = LoginStateEncryptionClientStub().decrypt_login_state(started.encrypted_login_state)
    return login_state, parse_qs(urlsplit(started.authorization_url).query)


def _start_from(forwarded_host_name: str | None, extra_redirect_uris: tuple[str, ...] = (_LOCAL_CALLBACK,)) -> tuple[LoginState, list[str]]:
    authorization_server_client = AuthorizationServerClientStub()
    started = StartLoginUseCase(
        login_state_encryption_client=LoginStateEncryptionClientStub(),
        authorization_server_client=authorization_server_client,
        redirect_uri=_APP_CALLBACK,
        extra_redirect_uris=extra_redirect_uris,
        clock=lambda: NOW,
    ).handle(StartLoginInputValue(return_to="/invite/abc", screen=LoginScreen.SIGN_IN, forwarded_host_name=forwarded_host_name))
    login_state = LoginStateEncryptionClientStub().decrypt_login_state(started.encrypted_login_state)
    return login_state, authorization_server_client.redirect_uris


def test_login_from_the_host_of_an_extra_callback_returns_to_it() -> None:
    login_state, redirect_uris = _start_from("localhost")

    assert (login_state.redirect_uri, redirect_uris) == (_LOCAL_CALLBACK, [_LOCAL_CALLBACK])


@pytest.mark.parametrize("forwarded_host_name", [None, "app.test", "evil.test", "localhost.evil.test"], ids=["no-header", "app", "other", "suffix"])
def test_login_from_any_other_host_returns_to_the_app(forwarded_host_name: str | None) -> None:
    login_state, redirect_uris = _start_from(forwarded_host_name)

    assert (login_state.redirect_uri, redirect_uris) == (_APP_CALLBACK, [_APP_CALLBACK])


def test_login_without_extra_callbacks_always_returns_to_the_app() -> None:
    login_state, _ = _start_from("localhost", extra_redirect_uris=())

    assert login_state.redirect_uri == _APP_CALLBACK


def test_login_picks_the_extra_callback_on_its_own_host() -> None:
    login_state, _ = _start_from("localhost", extra_redirect_uris=("https://preview.test/api/auth/callback", _LOCAL_CALLBACK))

    assert login_state.redirect_uri == _LOCAL_CALLBACK


def test_authorization_url_carries_the_state_and_the_s256_challenge_of_the_encrypted_verifier() -> None:
    login_state, query = _start("/invite/abc")

    # RFC 7636 §4.2: BASE64URL(SHA256(verifier)) without padding
    digest = hashlib.sha256(login_state.code_verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    assert query == {"state": [login_state.state], "code_challenge": [challenge]}


@pytest.mark.parametrize("screen", [LoginScreen.SIGN_IN, LoginScreen.SIGN_UP], ids=["sign-in", "sign-up"])
def test_login_asks_the_authorization_server_for_the_requested_screen(screen: LoginScreen) -> None:
    authorization_server_client = AuthorizationServerClientStub()
    use_case = StartLoginUseCase(
        login_state_encryption_client=LoginStateEncryptionClientStub(),
        authorization_server_client=authorization_server_client,
        redirect_uri=_APP_CALLBACK,
        clock=lambda: NOW,
    )

    use_case.handle(StartLoginInputValue(return_to="/invite/abc", screen=screen, forwarded_host_name=None))

    assert authorization_server_client.screens == [screen]


def test_code_verifier_length_is_within_the_rfc_range() -> None:
    login_state, _ = _start("/invite/abc")

    assert 43 <= len(login_state.code_verifier) <= 128


def test_state_carries_32_random_bytes_and_the_verifier_64() -> None:
    login_state, _ = _start("/invite/abc")

    assert (len(login_state.state), len(login_state.code_verifier)) == (43, 86)


def test_login_state_keeps_a_same_origin_return_to_and_the_time() -> None:
    login_state, _ = _start("/invite/abc?tab=1")

    assert (login_state.return_to, login_state.issued_at) == ("/invite/abc?tab=1", NOW)


def test_return_to_may_contain_spaces() -> None:
    login_state, _ = _start("/search?q=a b")

    assert login_state.return_to == "/search?q=a b"


@pytest.mark.parametrize(
    "return_to",
    [None, "", "dashboard", "//evil.com", "https://evil.com", "/\\evil.com", "/\t/evil.com", "/\n/evil.com"],
    ids=["missing", "empty", "relative", "protocol-relative", "absolute", "backslash", "tab", "newline"],
)
def test_unsafe_return_to_falls_back_to_the_root(return_to: str | None) -> None:
    login_state, _ = _start(return_to)

    assert login_state.return_to == "/"
