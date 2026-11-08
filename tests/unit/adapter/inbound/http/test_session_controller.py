import json

import pytest

from bff_subscriptions.adapter.inbound.http.session_controller import handle
from bff_subscriptions.domain.port.inbound.get_session_port import GetSessionInputValue
from tests.support.events import load_event
from tests.support.stubs import GetSessionPortStub

pytestmark = pytest.mark.unit


def test_session_passes_the_session_cookie_to_the_port() -> None:
    port = GetSessionPortStub()

    handle(load_event("unit", "session"), port)

    assert port.received == [GetSessionInputValue(session_id="session-1")]


def test_session_answers_identity_person_and_expiry_without_caching() -> None:
    response = handle(load_event("unit", "session"), GetSessionPortStub())

    assert (response["statusCode"], response["cookies"]) == (200, [])
    assert response["headers"] == {"Content-Type": "application/json", "Cache-Control": "private, no-store"}
    assert json.loads(response["body"]) == {"identityId": "identity-ana", "personId": "person-ana", "expiresAt": "2026-11-27T09:00:00.000Z"}


def test_request_without_session_cookie_is_unauthorized_before_the_port() -> None:
    event = load_event("unit", "session")
    del event["cookies"]
    port = GetSessionPortStub()

    response = handle(event, port)

    assert (response["statusCode"], response["cookies"], port.received) == (401, [], [])


def test_lost_session_is_unauthorized_and_drops_the_cookie() -> None:
    response = handle(load_event("unit", "session"), GetSessionPortStub(missing=True))

    assert response["statusCode"] == 401
    assert response["cookies"] == ["__Host-avl-session=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax"]
