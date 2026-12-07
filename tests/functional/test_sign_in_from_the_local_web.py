import pytest

from tests.support.expected import assert_matches
from tests.support.fixtures import load_event, load_response
from tests.support.web.sign_in import call_auth_function, load_event_with_cookies, sign_in

pytestmark = [
    pytest.mark.functional,
    pytest.mark.usefixtures("environment"),
    pytest.mark.wiremock_stubs("cognito/jwks.json", "secretsmanager/client_secret.json", "secretsmanager/login_state_secret.json"),
]


# The token stub answers only the local web's redirect_uri: the callback proves the login state carried it
@pytest.mark.wiremock_stubs("cognito/token_code_ana_from_the_local_web.json")
def test_a_sign_in_from_the_local_web_returns_to_it_and_signs_out_to_its_landing() -> None:
    signed_in = sign_in("http_api_v2_auth_login_from_the_local_web")

    signed_out = call_auth_function(load_event_with_cookies("http_api_v2_auth_logout_from_the_local_web", signed_in.session_cookie))

    assert_matches(signed_in.login, load_response("functional", "login_302_from_the_local_web"))
    assert_matches(signed_in.callback, load_response("functional", "callback_302"))
    assert_matches(signed_out, load_response("functional", "logout_302_from_the_local_web"))


def test_a_sign_in_from_an_unlisted_host_returns_to_the_app() -> None:
    login = call_auth_function(load_event("functional", "http_api_v2_auth_login_from_an_unlisted_host"))

    assert_matches(login, load_response("functional", "login_302"))
