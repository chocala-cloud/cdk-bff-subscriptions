from typing import Any

import pytest

from bff_subscriptions.web.domain.model.login_screen import LoginScreen
from bff_subscriptions.web.domain.port.inbound.start_login_port import StartLoginInputValue
from bff_subscriptions.web.lambdas import auth_function
from tests.support.expected import to_json_response
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHENTICATION_FUNCTION, create_lambda_context
from tests.support.web.stubs import StartLoginPortStub

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHENTICATION_FUNCTION)


def _wire(monkeypatch: pytest.MonkeyPatch, port: StartLoginPortStub) -> StartLoginPortStub:
    monkeypatch.setattr(auth_function, "_build_start_login_port", lambda: port)
    return port


def _handle(event_name: str) -> dict[str, Any]:
    return to_json_response(auth_function.handler(load_event("integration", event_name), _CONTEXT))


def test_login_passes_return_to_and_the_sign_in_screen_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, StartLoginPortStub())

    _handle("http_api_v2_auth_login")

    assert port.received == [StartLoginInputValue(return_to="/invite/abc", screen=LoginScreen.SIGN_IN, forwarded_host_name=None)]


@pytest.mark.parametrize(
    ("event_name", "expected"),
    [
        ("http_api_v2_auth_login_screen_signup", LoginScreen.SIGN_UP),
        ("http_api_v2_auth_login_screen_signin", LoginScreen.SIGN_IN),
        ("http_api_v2_auth_login_screen_signup_uppercase", LoginScreen.SIGN_IN),
    ],
    ids=["signup", "other-value", "other-case"],
)
def test_only_screen_signup_asks_for_the_sign_up_screen(monkeypatch: pytest.MonkeyPatch, event_name: str, expected: LoginScreen) -> None:
    port = _wire(monkeypatch, StartLoginPortStub())

    _handle(event_name)

    assert port.received == [StartLoginInputValue(return_to="/invite/abc", screen=expected, forwarded_host_name=None)]


def test_login_passes_the_forwarded_host_name_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, StartLoginPortStub())

    _handle("http_api_v2_auth_login_from_the_local_web")

    assert [received.forwarded_host_name for received in port.received] == ["localhost"]


def test_login_redirects_to_cognito_with_a_ten_minute_login_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, StartLoginPortStub())

    response = _handle("http_api_v2_auth_login")

    assert response == load_response("integration", "login_302")
