import pytest

from bff_subscriptions.adapter.inbound.http.login_controller import handle
from bff_subscriptions.domain.port.inbound.start_login_port import StartLoginInputValue
from tests.support.events import load_event
from tests.support.stubs import StartLoginPortStub

pytestmark = pytest.mark.unit


def test_login_passes_return_to_to_the_port() -> None:
    port = StartLoginPortStub()

    handle(load_event("unit", "login"), port)

    assert port.received == [StartLoginInputValue(return_to="/invite/abc")]


def test_login_redirects_to_cognito_with_a_ten_minute_login_cookie() -> None:
    response = handle(load_event("unit", "login"), StartLoginPortStub())

    assert response == {
        "statusCode": 302,
        "headers": {"Location": "https://auth.test/oauth2/authorize?state=s", "Cache-Control": "private, no-store"},
        "cookies": ["__Host-avl-login=encrypted-login-state; Max-Age=600; Path=/; Secure; HttpOnly; SameSite=Lax"],
    }
