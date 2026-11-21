import json

import pytest

from bff_subscriptions.web.adapter.inbound.http.identity_controller import handle
from bff_subscriptions.web.domain.port.inbound.get_identity_port import GetIdentityInputValue
from tests.support.events import load_event
from tests.support.web.responses import to_set_cookie_headers
from tests.support.web.stubs import GetIdentityPortStub

pytestmark = pytest.mark.unit


def test_identity_of_the_authorizer_context_is_asked_to_the_port() -> None:
    port = GetIdentityPortStub()

    handle(load_event("unit", "identities_me"), port)

    assert port.received == [GetIdentityInputValue(identity_id="identity-ana")]


def test_identity_answers_its_id_person_and_email_without_caching() -> None:
    response = handle(load_event("unit", "identities_me"), GetIdentityPortStub())

    assert (response.status_code, to_set_cookie_headers(response)) == (200, [])
    assert response.headers == {"Content-Type": "application/json", "Cache-Control": "private, no-store"}
    assert json.loads(str(response.body)) == {"identityId": "identity-ana", "personId": "person-ana", "email": "ana@example.com"}


def test_identity_the_port_cannot_answer_is_not_found() -> None:
    response = handle(load_event("unit", "identities_me"), GetIdentityPortStub(missing=True))

    assert (response.status_code, to_set_cookie_headers(response)) == (404, [])
    assert json.loads(str(response.body)) == {"message": "identity not found"}


def test_request_without_an_identity_in_the_authorizer_context_is_unauthorized_before_the_port() -> None:
    event = load_event("unit", "identities_me")
    del event["requestContext"]["authorizer"]
    port = GetIdentityPortStub()

    response = handle(event, port)

    assert (response.status_code, port.received) == (401, [])
