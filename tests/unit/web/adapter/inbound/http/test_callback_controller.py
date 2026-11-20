import pytest

from bff_subscriptions.web.adapter.inbound.http.callback_controller import handle
from bff_subscriptions.web.domain.port.inbound.complete_login_port import CompleteLoginInputValue
from tests.support.events import load_event
from tests.support.web.responses import to_set_cookie_headers
from tests.support.web.stubs import CompleteLoginPortStub

pytestmark = pytest.mark.unit

_EXPIRED_LOGIN_COOKIE = "__Host-avl-login=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"


def test_callback_passes_code_state_and_login_cookie_to_the_port() -> None:
    port = CompleteLoginPortStub()

    handle(load_event("unit", "callback"), port)

    assert port.received == [CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state="encrypted-login-state")]


def test_callback_sets_the_session_cookie_and_returns_to_the_app() -> None:
    response = handle(load_event("unit", "callback"), CompleteLoginPortStub())

    assert (response.status_code, response.headers, response.body) == (
        302,
        {"Location": "/invite/abc", "Cache-Control": "private, no-store"},
        None,
    )
    assert to_set_cookie_headers(response) == [
        "__Host-avl-session=session-1; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax",
        _EXPIRED_LOGIN_COOKIE,
    ]


@pytest.mark.parametrize("missing", ["code", "state"])
def test_callback_without_code_or_state_is_rejected_before_the_port(missing: str) -> None:
    event = load_event("unit", "callback")
    del event["queryStringParameters"][missing]
    port = CompleteLoginPortStub()

    response = handle(event, port)

    assert (response.status_code, to_set_cookie_headers(response), port.received) == (401, [_EXPIRED_LOGIN_COOKIE], [])


def test_callback_without_login_cookie_is_rejected_before_the_port() -> None:
    event = load_event("unit", "callback")
    del event["cookies"]
    port = CompleteLoginPortStub()

    response = handle(event, port)

    assert (response.status_code, port.received) == (401, [])


def test_rejected_login_answers_401_and_drops_the_login_cookie() -> None:
    response = handle(load_event("unit", "callback"), CompleteLoginPortStub(rejects=True))

    assert (response.status_code, response.headers, response.body) == (401, {"Cache-Control": "private, no-store"}, None)
    assert to_set_cookie_headers(response) == [_EXPIRED_LOGIN_COOKIE]
