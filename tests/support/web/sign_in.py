from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlsplit

from bff_subscriptions.web.lambdas import auth_function, origin_authorizer_function, session_authorizer_function
from tests.support.expected import to_json_response
from tests.support.fixtures import load_event
from tests.support.lambda_context import AUTHENTICATION_FUNCTION, AUTHORIZATION_ORIGIN_FUNCTION, AUTHORIZATION_SESSION_FUNCTION, create_lambda_context

_AUTHENTICATION = create_lambda_context(AUTHENTICATION_FUNCTION)
_AUTHORIZATION = create_lambda_context(AUTHORIZATION_SESSION_FUNCTION)
_ORIGIN = create_lambda_context(AUTHORIZATION_ORIGIN_FUNCTION)


@dataclass(frozen=True)
class SignIn:
    login: dict[str, Any]
    callback: dict[str, Any]
    session_cookie: str


def call_auth_function(event: dict[str, Any]) -> dict[str, Any]:
    return to_json_response(auth_function.handler(event, _AUTHENTICATION))


def call_session_authorizer(event: dict[str, Any]) -> dict[str, Any]:
    response: dict[str, Any] = session_authorizer_function.handler(event, _AUTHORIZATION)
    return response


def call_origin_authorizer(event: dict[str, Any]) -> dict[str, Any]:
    response: dict[str, Any] = origin_authorizer_function.handler(event, _ORIGIN)
    return response


def to_cookie(set_cookie: str) -> str:
    return set_cookie.split(";", 1)[0]


def load_event_with_cookies(name: str, *cookies: str) -> dict[str, Any]:
    event = load_event("functional", name)
    event["cookies"] = list(cookies)
    if "identitySource" in event:
        event["identitySource"] = list(cookies)
    return event


def sign_in(login_event_name: str = "http_api_v2_auth_login") -> SignIn:
    login = call_auth_function(load_event("functional", login_event_name))
    state = parse_qs(urlsplit(login["headers"]["Location"]).query)["state"][0]
    callback_event = load_event_with_cookies("http_api_v2_auth_callback", to_cookie(login["cookies"][0]))
    callback_event["queryStringParameters"]["state"] = state
    callback = call_auth_function(callback_event)
    return SignIn(login=login, callback=callback, session_cookie=to_cookie(callback["cookies"][0]))
