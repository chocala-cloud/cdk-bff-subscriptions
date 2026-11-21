import pytest

from bff_subscriptions.web.adapter.inbound.http.login_controller import handle
from bff_subscriptions.web.domain.model.login_screen import LoginScreen
from bff_subscriptions.web.domain.port.inbound.start_login_port import StartLoginInputValue
from tests.support.events import load_event
from tests.support.web.responses import to_set_cookie_headers
from tests.support.web.stubs import StartLoginPortStub

pytestmark = pytest.mark.unit


def test_login_passes_return_to_and_the_sign_in_screen_to_the_port() -> None:
    port = StartLoginPortStub()

    handle(load_event("unit", "login"), port)

    assert port.received == [StartLoginInputValue(return_to="/invite/abc", screen=LoginScreen.SIGN_IN, forwarded_host_name=None)]


@pytest.mark.parametrize(
    ("screen", "expected"),
    [("signup", LoginScreen.SIGN_UP), ("signin", LoginScreen.SIGN_IN), ("SIGNUP", LoginScreen.SIGN_IN)],
    ids=["signup", "other-value", "other-case"],
)
def test_only_screen_signup_asks_for_the_sign_up_screen(screen: str, expected: LoginScreen) -> None:
    event = load_event("unit", "login")
    event["queryStringParameters"]["screen"] = screen
    port = StartLoginPortStub()

    handle(event, port)

    assert port.received == [StartLoginInputValue(return_to="/invite/abc", screen=expected, forwarded_host_name=None)]


def test_login_passes_the_forwarded_host_name_to_the_port() -> None:
    event = load_event("unit", "login")
    event["headers"]["x-forwarded-host"] = "localhost:3001"
    port = StartLoginPortStub()

    handle(event, port)

    assert [received.forwarded_host_name for received in port.received] == ["localhost"]


def test_login_redirects_to_cognito_with_a_ten_minute_login_cookie() -> None:
    response = handle(load_event("unit", "login"), StartLoginPortStub())

    assert (response.status_code, response.headers, response.body) == (
        302,
        {"Location": "https://auth.test/oauth2/authorize?state=s", "Cache-Control": "private, no-store"},
        None,
    )
    assert to_set_cookie_headers(response) == ["__Host-avl-login=encrypted-login-state; Path=/; Max-Age=600; HttpOnly; Secure; SameSite=Lax"]
