import pytest
from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2
from aws_lambda_powertools.utilities.data_classes.api_gateway_authorizer_event import APIGatewayAuthorizerEventV2

from bff_subscriptions.web.common.util.adapter.http.cookie import LOGIN_COOKIE, SESSION_COOKIE, build_cookie, build_expired_cookie, get_cookie
from tests.support.fixtures import load_event

pytestmark = pytest.mark.integration


def _request_with_cookies(cookies: list[str]) -> APIGatewayProxyEventV2:
    event = load_event("integration", "http_api_v2_auth_login")
    event["cookies"] = cookies
    return APIGatewayProxyEventV2(event)


def test_cookie_names_match_build_cookie_name_of_the_web() -> None:
    assert (SESSION_COOKIE, LOGIN_COOKIE) == ("__Host-avl-session", "__Host-avl-login")


def test_session_cookie_is_host_only_http_only_and_lax() -> None:
    cookie = build_cookie(SESSION_COOKIE, "abc", 2592000)

    assert str(cookie) == "__Host-avl-session=abc; Path=/; Max-Age=2592000; HttpOnly; Secure; SameSite=Lax"


def test_expired_cookie_has_no_value_and_no_age() -> None:
    assert str(build_expired_cookie(LOGIN_COOKIE)) == "__Host-avl-login=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"


def test_get_cookie_finds_the_named_cookie_among_others() -> None:
    request = _request_with_cookies(["theme=dark", f"{LOGIN_COOKIE}=encrypted-login-state"])

    assert get_cookie(request, LOGIN_COOKIE) == "encrypted-login-state"


def test_get_cookie_keeps_a_value_that_contains_equals_signs() -> None:
    request = _request_with_cookies([f"{SESSION_COOKIE}=abc=="])

    assert get_cookie(request, SESSION_COOKIE) == "abc=="


@pytest.mark.parametrize("cookies", [[], ["theme=dark"], [f"{LOGIN_COOKIE}-old=stale"]], ids=["none", "other", "same-prefix"])
def test_get_cookie_is_none_when_the_cookie_is_absent(cookies: list[str]) -> None:
    assert get_cookie(_request_with_cookies(cookies), LOGIN_COOKIE) is None


def test_get_cookie_reads_the_cookies_of_an_authorizer_request() -> None:
    request = APIGatewayAuthorizerEventV2(load_event("integration", "api_gateway_authorizer_v2_session"))

    assert get_cookie(request, SESSION_COOKIE) == "session-1"


def test_get_cookie_is_none_for_an_authorizer_request_without_cookies() -> None:
    event = load_event("integration", "api_gateway_authorizer_v2_session_without_session_cookie")

    assert get_cookie(APIGatewayAuthorizerEventV2(event), SESSION_COOKIE) is None
