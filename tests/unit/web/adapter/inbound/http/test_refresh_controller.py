import json

import pytest

from bff_subscriptions.web.adapter.inbound.http.refresh_controller import handle
from bff_subscriptions.web.domain.port.inbound.refresh_session_port import RefreshSessionInputValue
from tests.support.events import load_event
from tests.support.web.responses import to_set_cookie_headers
from tests.support.web.stubs import RefreshSessionPortStub

pytestmark = pytest.mark.unit


def test_refresh_passes_the_session_cookie_to_the_port() -> None:
    port = RefreshSessionPortStub()

    handle(load_event("unit", "refresh"), port)

    assert port.received == [RefreshSessionInputValue(session_id="session-1")]


def test_refresh_answers_the_session_with_a_rotated_cookie() -> None:
    response = handle(load_event("unit", "refresh"), RefreshSessionPortStub())

    assert response.status_code == 200
    assert response.headers == {"Content-Type": "application/json", "Cache-Control": "private, no-store"}
    assert to_set_cookie_headers(response) == ["__Host-avl-session=session-2; Path=/; Max-Age=2588400; HttpOnly; Secure; SameSite=Lax"]
    assert json.loads(str(response.body)) == {"identityId": "identity-ana", "personId": "person-ana", "expiresAt": "2026-11-27T09:00:00.000Z"}


def test_refresh_without_session_cookie_is_unauthorized_before_the_port() -> None:
    event = load_event("unit", "refresh")
    del event["cookies"]
    port = RefreshSessionPortStub()

    response = handle(event, port)

    assert (response.status_code, to_set_cookie_headers(response), port.received) == (401, [], [])


def test_refused_refresh_is_unauthorized_and_drops_the_cookie() -> None:
    response = handle(load_event("unit", "refresh"), RefreshSessionPortStub(missing=True))

    assert (response.status_code, to_set_cookie_headers(response)) == (
        401,
        ["__Host-avl-session=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"],
    )
