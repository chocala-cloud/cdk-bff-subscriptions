from typing import Any

import pytest

from bff_subscriptions.web.domain.port.inbound.authorize_session_port import AuthorizeSessionInputValue
from bff_subscriptions.web.lambdas import session_authorizer_function
from tests.support.factory.session import create_session
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHORIZATION_SESSION_FUNCTION, create_lambda_context
from tests.support.web.stubs import AuthorizeSessionPortStub

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHORIZATION_SESSION_FUNCTION)


def _wire(monkeypatch: pytest.MonkeyPatch, port: AuthorizeSessionPortStub) -> AuthorizeSessionPortStub:
    monkeypatch.setattr(session_authorizer_function, "_build_authorize_session_port", lambda: port)
    return port


def _authorize(event_name: str) -> dict[str, Any]:
    response: dict[str, Any] = session_authorizer_function.handler(load_event("integration", event_name), _CONTEXT)
    return response


def test_authorizer_passes_the_session_cookie_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, AuthorizeSessionPortStub())

    _authorize("api_gateway_authorizer_v2_session")

    assert port.received == [AuthorizeSessionInputValue(session_id="session-1")]


def test_session_with_a_person_is_allowed_with_identity_and_person(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, AuthorizeSessionPortStub())

    response = _authorize("api_gateway_authorizer_v2_session")

    assert response == load_response("integration", "authorizer_allowed_with_a_person")


def test_session_without_a_person_leaves_the_person_out_of_the_context(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, AuthorizeSessionPortStub(session=create_session(identity_id="identity-leo", person_id=None)))

    response = _authorize("api_gateway_authorizer_v2_session")

    assert response == load_response("integration", "authorizer_allowed_without_a_person")


def test_session_gets_the_same_answer_on_every_route(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, AuthorizeSessionPortStub())

    responses = [_authorize(name) for name in ("api_gateway_authorizer_v2_session", "api_gateway_authorizer_v2_session_identities_me")]

    allowed = load_response("integration", "authorizer_allowed_with_a_person")
    assert responses == [allowed, allowed]
    assert port.received == [AuthorizeSessionInputValue(session_id="session-1")] * 2


def test_request_without_session_cookie_is_unauthorized_before_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, AuthorizeSessionPortStub())

    response = _authorize("api_gateway_authorizer_v2_session_without_session_cookie")

    assert (response, port.received) == (load_response("integration", "authorizer_unauthorized"), [])


def test_lost_session_is_unauthorized(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, AuthorizeSessionPortStub(missing=True))

    response = _authorize("api_gateway_authorizer_v2_session")

    assert response == load_response("integration", "authorizer_unauthorized")
