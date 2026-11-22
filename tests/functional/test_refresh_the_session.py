from typing import Any

import pytest

from tests.support.expected import assert_matches
from tests.support.fixtures import load_event, load_response
from tests.support.web.sign_in import call_auth_function, load_event_with_cookies, sign_in, to_cookie

pytestmark = [
    pytest.mark.functional,
    pytest.mark.usefixtures("environment"),
    pytest.mark.wiremock_stubs("cognito/jwks.json", "secretsmanager/client_secret.json", "secretsmanager/login_state_secret.json"),
]


def _read_identity(identity_id: str) -> dict[str, Any]:
    event = load_event("functional", "http_api_v2_auth_identities_me")
    event["requestContext"]["authorizer"]["lambda"]["identityId"] = identity_id
    return call_auth_function(event)


@pytest.mark.wiremock_stubs("cognito/token_code_ana.json", "cognito/token_refresh_ana_with_a_new_email.json")
def test_refresh_rotates_the_session_cookie_and_stores_the_email_cognito_has_now() -> None:
    signed_in = sign_in()

    refreshed = call_auth_function(load_event_with_cookies("http_api_v2_auth_refresh", signed_in.session_cookie))
    rotated_cookie = to_cookie(refreshed["cookies"][0])
    with_the_old_cookie = call_auth_function(load_event_with_cookies("http_api_v2_auth_session", signed_in.session_cookie))
    with_the_rotated_cookie = call_auth_function(load_event_with_cookies("http_api_v2_auth_session", rotated_cookie))
    identity = _read_identity(with_the_rotated_cookie["body"]["identityId"])

    assert_matches(refreshed, load_response("functional", "refresh_200"))
    assert rotated_cookie != signed_in.session_cookie
    assert with_the_old_cookie == load_response("functional", "session_401_dropping_the_session_cookie")
    assert_matches(with_the_rotated_cookie, load_response("functional", "session_200"))
    assert_matches(identity, load_response("functional", "identity_200_with_a_new_email"))
