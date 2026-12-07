import pytest

from tests.support.expected import assert_matches
from tests.support.fixtures import load_response
from tests.support.web.sign_in import call_auth_function, load_event_with_cookies, sign_in

pytestmark = [
    pytest.mark.functional,
    pytest.mark.usefixtures("environment"),
    pytest.mark.wiremock_stubs("cognito/jwks.json", "secretsmanager/client_secret.json", "secretsmanager/login_state_secret.json"),
]


@pytest.mark.wiremock_stubs("cognito/token_code_ana.json")
def test_sign_out_ends_the_session_and_returns_to_the_landing() -> None:
    signed_in = sign_in()

    signed_out = call_auth_function(load_event_with_cookies("http_api_v2_auth_logout", signed_in.session_cookie))
    after = call_auth_function(load_event_with_cookies("http_api_v2_auth_session", signed_in.session_cookie))

    assert_matches(signed_out, load_response("functional", "logout_302"))
    assert after == load_response("functional", "session_401_dropping_the_session_cookie")
