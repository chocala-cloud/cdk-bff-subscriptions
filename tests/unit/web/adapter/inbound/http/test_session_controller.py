import json

import pytest

from bff_subscriptions.web.adapter.inbound.http.session_controller import handle
from bff_subscriptions.web.domain.port.inbound.get_session_port import GetSessionInputValue
from tests.support.events import load_event
from tests.support.web.responses import to_set_cookie_headers
from tests.support.web.stubs import GetSessionPortStub

pytestmark = pytest.mark.unit


def test_session_passes_the_session_cookie_to_the_port() -> None:
    port = GetSessionPortStub()

    handle(load_event("unit", "session"), port)

    assert port.received == [GetSessionInputValue(session_id="session-1")]


def test_session_answers_identity_person_and_expiry_without_caching() -> None:
    response = handle(load_event("unit", "session"), GetSessionPortStub())

    assert (response.status_code, to_set_cookie_headers(response)) == (200, [])
    assert response.headers == {"Content-Type": "application/json", "Cache-Control": "private, no-store"}
    assert json.loads(str(response.body)) == {"identityId": "identity-ana", "personId": "person-ana", "expiresAt": "2026-11-27T09:00:00.000Z"}


def test_request_without_session_cookie_is_unauthorized_before_the_port() -> None:
    event = load_event("unit", "session")
    del event["cookies"]
    port = GetSessionPortStub()

    response = handle(event, port)

    assert (response.status_code, to_set_cookie_headers(response), port.received) == (401, [], [])


def test_lost_session_is_unauthorized_and_drops_the_cookie() -> None:
    response = handle(load_event("unit", "session"), GetSessionPortStub(missing=True))

    assert response.status_code == 401
    assert to_set_cookie_headers(response) == ["__Host-avl-session=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"]
