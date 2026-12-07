from typing import TYPE_CHECKING, Any

import pytest

from tests.support.expected import assert_matches
from tests.support.fixtures import load_event, load_response
from tests.support.web.sign_in import call_auth_function, load_event_with_cookies, sign_in

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

pytestmark = [
    pytest.mark.functional,
    pytest.mark.usefixtures("environment"),
    pytest.mark.wiremock_stubs("cognito/jwks.json", "secretsmanager/client_secret.json", "secretsmanager/login_state_secret.json"),
]


def _read_identity(identity_id: str) -> dict[str, Any]:
    event = load_event("functional", "http_api_v2_auth_identities_me")
    event["requestContext"]["authorizer"]["lambda"]["identityId"] = identity_id
    return call_auth_function(event)


@pytest.mark.wiremock_stubs("cognito/token_code_ana.json")
def test_a_first_sign_in_creates_the_identity_and_opens_its_session(identities_table: Table) -> None:
    signed_in = sign_in()

    session = call_auth_function(load_event_with_cookies("http_api_v2_auth_session", signed_in.session_cookie))
    identity = _read_identity(session["body"]["identityId"])

    assert_matches(signed_in.login, load_response("functional", "login_302"))
    assert_matches(signed_in.callback, load_response("functional", "callback_302"))
    assert_matches(session, load_response("functional", "session_200"))
    assert_matches(identity, load_response("functional", "identity_200"))
    (stored,) = identities_table.scan()["Items"]
    assert (stored["identityId"], stored["personId"]) == (session["body"]["identityId"], session["body"]["personId"])


@pytest.mark.wiremock_stubs("cognito/token_code_ana.json")
@pytest.mark.dynamodb_items("identities", "ana.json")
def test_a_known_identity_signs_in_with_its_ids_and_stores_the_email_of_the_id_token() -> None:
    signed_in = sign_in()

    session = call_auth_function(load_event_with_cookies("http_api_v2_auth_session", signed_in.session_cookie))
    identity = _read_identity("01JD8X3Q5M7G2V9K4T6R8W0Y1Z")

    assert_matches(session, load_response("functional", "session_200_of_ana"))
    assert_matches(identity, load_response("functional", "identity_200_of_ana"))
