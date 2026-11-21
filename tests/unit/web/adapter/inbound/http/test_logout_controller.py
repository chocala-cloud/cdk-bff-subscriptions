import pytest

from bff_subscriptions.web.adapter.inbound.http.logout_controller import handle
from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutInputValue
from tests.support.events import load_event
from tests.support.web.responses import to_set_cookie_headers
from tests.support.web.stubs import LogoutPortStub

pytestmark = pytest.mark.unit


def test_logout_ends_the_session_and_redirects_to_cognito_logout() -> None:
    port = LogoutPortStub()

    response = handle(load_event("unit", "logout"), port)

    assert port.received == [LogoutInputValue(session_id="session-1", forwarded_host_name=None)]
    assert (response.status_code, response.headers, response.body) == (
        302,
        {"Location": "https://auth.test/logout?client_id=client-1", "Cache-Control": "private, no-store"},
        None,
    )
    assert to_set_cookie_headers(response) == ["__Host-avl-session=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"]


def test_logout_without_session_cookie_still_redirects() -> None:
    event = load_event("unit", "logout")
    del event["cookies"]
    port = LogoutPortStub()

    response = handle(event, port)

    assert (response.status_code, port.received) == (302, [LogoutInputValue(session_id=None, forwarded_host_name=None)])


def test_logout_passes_the_forwarded_host_name_to_the_port() -> None:
    event = load_event("unit", "logout")
    event["headers"]["x-forwarded-host"] = "localhost:3001"
    port = LogoutPortStub()

    handle(event, port)

    assert port.received == [LogoutInputValue(session_id="session-1", forwarded_host_name="localhost")]
