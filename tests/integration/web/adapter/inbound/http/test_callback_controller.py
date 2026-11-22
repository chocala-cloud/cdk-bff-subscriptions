from typing import Any

import pytest

from bff_subscriptions.web.domain.port.inbound.complete_login_port import CompleteLoginInputValue
from bff_subscriptions.web.lambdas import auth_function
from tests.support.expected import to_json_response
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHENTICATION_FUNCTION, create_lambda_context
from tests.support.web.stubs import CompleteLoginPortStub

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHENTICATION_FUNCTION)


def _wire(monkeypatch: pytest.MonkeyPatch, port: CompleteLoginPortStub) -> CompleteLoginPortStub:
    monkeypatch.setattr(auth_function, "_build_complete_login_port", lambda: port)
    return port


def _handle(event_name: str) -> dict[str, Any]:
    return to_json_response(auth_function.handler(load_event("integration", event_name), _CONTEXT))


def test_callback_passes_code_state_and_login_cookie_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, CompleteLoginPortStub())

    _handle("http_api_v2_auth_callback")

    assert port.received == [CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state="encrypted-login-state")]


def test_callback_sets_the_session_cookie_and_returns_to_the_app(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, CompleteLoginPortStub())

    response = _handle("http_api_v2_auth_callback")

    assert response == load_response("integration", "callback_302")


@pytest.mark.parametrize(
    "event_name",
    ["http_api_v2_auth_callback_without_code", "http_api_v2_auth_callback_without_state", "http_api_v2_auth_callback_without_login_cookie"],
    ids=["without-code", "without-state", "without-login-cookie"],
)
def test_callback_without_code_state_or_login_cookie_is_rejected_before_the_port(monkeypatch: pytest.MonkeyPatch, event_name: str) -> None:
    port = _wire(monkeypatch, CompleteLoginPortStub())

    response = _handle(event_name)

    assert (response, port.received) == (load_response("integration", "callback_401"), [])


def test_rejected_login_answers_401_and_drops_the_login_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, CompleteLoginPortStub(rejects=True))

    response = _handle("http_api_v2_auth_callback")

    assert response == load_response("integration", "callback_401")
