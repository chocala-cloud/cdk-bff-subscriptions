from typing import Any

import pytest

from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutInputValue
from bff_subscriptions.web.lambdas import auth_function
from tests.support.expected import to_json_response
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHENTICATION_FUNCTION, create_lambda_context
from tests.support.web.stubs import LogoutPortStub

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHENTICATION_FUNCTION)


def _wire(monkeypatch: pytest.MonkeyPatch, port: LogoutPortStub) -> LogoutPortStub:
    monkeypatch.setattr(auth_function, "_build_logout_port", lambda: port)
    return port


def _handle(event_name: str) -> dict[str, Any]:
    return to_json_response(auth_function.handler(load_event("integration", event_name), _CONTEXT))


def test_logout_ends_the_session_and_redirects_to_cognito_logout(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, LogoutPortStub())

    response = _handle("http_api_v2_auth_logout")

    assert port.received == [LogoutInputValue(session_id="session-1", forwarded_host_name=None)]
    assert response == load_response("integration", "logout_302")


def test_logout_without_session_cookie_still_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, LogoutPortStub())

    response = _handle("http_api_v2_auth_logout_without_session_cookie")

    assert (response, port.received) == (load_response("integration", "logout_302"), [LogoutInputValue(session_id=None, forwarded_host_name=None)])


def test_logout_passes_the_forwarded_host_name_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, LogoutPortStub())

    _handle("http_api_v2_auth_logout_from_the_local_web")

    assert port.received == [LogoutInputValue(session_id="session-1", forwarded_host_name="localhost")]
