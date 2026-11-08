import json

import pytest

from bff_subscriptions.adapter.inbound.http.refresh_controller import handle
from bff_subscriptions.domain.port.inbound.refresh_session_port import RefreshSessionInputValue
from tests.support.events import load_event
from tests.support.stubs import RefreshSessionPortStub

pytestmark = pytest.mark.unit


def test_refresh_passes_the_session_cookie_to_the_port() -> None:
    port = RefreshSessionPortStub()

    handle(load_event("unit", "refresh"), port)

    assert port.received == [RefreshSessionInputValue(session_id="session-1")]


def test_refresh_answers_the_session_with_a_rotated_cookie() -> None:
    response = handle(load_event("unit", "refresh"), RefreshSessionPortStub())

    assert response["statusCode"] == 200
    assert response["headers"] == {"Content-Type": "application/json", "Cache-Control": "private, no-store"}
    assert response["cookies"] == ["__Host-avl-session=session-2; Max-Age=2588400; Path=/; Secure; HttpOnly; SameSite=Lax"]
    assert json.loads(response["body"]) == {"identityId": "identity-ana", "personId": "person-ana", "expiresAt": "2026-11-27T09:00:00.000Z"}


def test_refresh_without_session_cookie_is_unauthorized_before_the_port() -> None:
    event = load_event("unit", "refresh")
    del event["cookies"]
    port = RefreshSessionPortStub()

    response = handle(event, port)

    assert (response["statusCode"], response["cookies"], port.received) == (401, [], [])


def test_refused_refresh_is_unauthorized_and_drops_the_cookie() -> None:
    response = handle(load_event("unit", "refresh"), RefreshSessionPortStub(missing=True))

    assert (response["statusCode"], response["cookies"]) == (401, ["__Host-avl-session=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax"])
