from typing import Any

import pytest

from bff_subscriptions.web.domain.port.inbound.refresh_session_port import RefreshSessionInputValue
from bff_subscriptions.web.lambdas import auth_function
from tests.support.expected import to_json_response
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHENTICATION_FUNCTION, create_lambda_context
from tests.support.web.stubs import RefreshSessionPortStub

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHENTICATION_FUNCTION)


def _wire(monkeypatch: pytest.MonkeyPatch, port: RefreshSessionPortStub) -> RefreshSessionPortStub:
    monkeypatch.setattr(auth_function, "_build_refresh_session_port", lambda: port)
    return port


def _handle(event_name: str) -> dict[str, Any]:
    return to_json_response(auth_function.handler(load_event("integration", event_name), _CONTEXT))


def test_refresh_passes_the_session_cookie_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, RefreshSessionPortStub())

    _handle("http_api_v2_auth_refresh")

    assert port.received == [RefreshSessionInputValue(session_id="session-1")]


def test_refresh_answers_the_session_with_a_rotated_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, RefreshSessionPortStub())

    response = _handle("http_api_v2_auth_refresh")

    assert response == load_response("integration", "refresh_200")


def test_refresh_without_session_cookie_is_unauthorized_before_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, RefreshSessionPortStub())

    response = _handle("http_api_v2_auth_refresh_without_session_cookie")

    assert (response, port.received) == (load_response("integration", "refresh_401"), [])


def test_refused_refresh_is_unauthorized_and_drops_the_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, RefreshSessionPortStub(missing=True))

    response = _handle("http_api_v2_auth_refresh")

    assert response == load_response("integration", "refresh_401_dropping_the_session_cookie")
