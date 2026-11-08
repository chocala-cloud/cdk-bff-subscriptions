import pytest

from bff_subscriptions.adapter.inbound.http.logout_controller import handle
from bff_subscriptions.domain.port.inbound.logout_port import LogoutInputValue
from tests.support.events import load_event
from tests.support.stubs import LogoutPortStub

pytestmark = pytest.mark.unit


def test_logout_ends_the_session_and_redirects_to_cognito_logout() -> None:
    port = LogoutPortStub()

    response = handle(load_event("unit", "logout"), port)

    assert port.received == [LogoutInputValue(session_id="session-1")]
    assert response == {
        "statusCode": 302,
        "headers": {"Location": "https://auth.test/logout?client_id=client-1", "Cache-Control": "private, no-store"},
        "cookies": ["__Host-avl-session=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax"],
    }


def test_logout_without_session_cookie_still_redirects() -> None:
    event = load_event("unit", "logout")
    del event["cookies"]
    port = LogoutPortStub()

    response = handle(event, port)

    assert (response["statusCode"], port.received) == (302, [LogoutInputValue(session_id=None)])
