from typing import Any

import pytest

from bff_subscriptions.web.domain.port.inbound.get_identity_port import GetIdentityInputValue
from bff_subscriptions.web.lambdas import auth_function
from tests.support.expected import to_json_response
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHENTICATION_FUNCTION, create_lambda_context
from tests.support.web.stubs import GetIdentityPortStub

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHENTICATION_FUNCTION)


def _wire(monkeypatch: pytest.MonkeyPatch, port: GetIdentityPortStub) -> GetIdentityPortStub:
    monkeypatch.setattr(auth_function, "_build_get_identity_port", lambda: port)
    return port


def _handle(event_name: str) -> dict[str, Any]:
    return to_json_response(auth_function.handler(load_event("integration", event_name), _CONTEXT))


def test_identity_of_the_authorizer_context_is_asked_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, GetIdentityPortStub())

    _handle("http_api_v2_auth_identities_me")

    assert port.received == [GetIdentityInputValue(identity_id="identity-ana")]


def test_identity_answers_its_id_person_and_email_without_caching(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, GetIdentityPortStub())

    response = _handle("http_api_v2_auth_identities_me")

    assert response == load_response("integration", "identity_200")


def test_identity_the_port_cannot_answer_is_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, GetIdentityPortStub(missing=True))

    response = _handle("http_api_v2_auth_identities_me")

    assert response == load_response("integration", "identity_404")


def test_request_without_an_identity_in_the_authorizer_context_is_unauthorized_before_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, GetIdentityPortStub())

    response = _handle("http_api_v2_auth_identities_me_without_identity")

    assert (response, port.received) == (load_response("integration", "identity_401"), [])
