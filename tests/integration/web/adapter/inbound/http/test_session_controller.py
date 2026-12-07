from typing import Any

import pytest

from bff_subscriptions.web.domain.port.inbound.get_session_port import GetSessionInputValue
from bff_subscriptions.web.lambdas import auth_function
from tests.support.expected import to_json_response
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHENTICATION_FUNCTION, create_lambda_context
from tests.support.web.stubs import GetSessionPortStub

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHENTICATION_FUNCTION)


def _wire(monkeypatch: pytest.MonkeyPatch, port: GetSessionPortStub) -> GetSessionPortStub:
    monkeypatch.setattr(auth_function, "_build_get_session_port", lambda: port)
    return port


def _handle(event_name: str) -> dict[str, Any]:
    return to_json_response(auth_function.handler(load_event("integration", event_name), _CONTEXT))


def test_session_passes_the_session_cookie_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, GetSessionPortStub())

    _handle("http_api_v2_auth_session")

    assert port.received == [GetSessionInputValue(session_id="session-1")]


def test_session_answers_identity_person_and_expiry_without_caching(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, GetSessionPortStub())

    response = _handle("http_api_v2_auth_session")

    assert response == load_response("integration", "session_200")


def test_request_without_session_cookie_is_unauthorized_before_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, GetSessionPortStub())

    response = _handle("http_api_v2_auth_session_without_session_cookie")

    assert (response, port.received) == (load_response("integration", "session_401"), [])


def test_lost_session_is_unauthorized_and_drops_the_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, GetSessionPortStub(missing=True))

    response = _handle("http_api_v2_auth_session")

    assert response == load_response("integration", "session_401_dropping_the_session_cookie")
