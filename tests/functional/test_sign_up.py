import pytest

from tests.support.expected import assert_matches
from tests.support.fixtures import load_event, load_response
from tests.support.web.sign_in import call_auth_function

pytestmark = [
    pytest.mark.functional,
    pytest.mark.usefixtures("environment"),
    pytest.mark.wiremock_stubs("cognito/jwks.json", "secretsmanager/client_secret.json", "secretsmanager/login_state_secret.json"),
]


def test_sign_up_sends_the_person_to_cognito_sign_up_with_the_pkce_request() -> None:
    login = call_auth_function(load_event("functional", "http_api_v2_auth_login_screen_signup"))

    assert_matches(login, load_response("functional", "login_302_sign_up"))
