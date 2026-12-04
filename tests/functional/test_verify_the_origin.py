import pytest

from tests.support.containers import WireMock
from tests.support.expected import assert_matches
from tests.support.fixtures import load_event, load_response
from tests.support.web.sign_in import call_origin_authorizer, call_session_authorizer, load_event_with_cookies, sign_in

pytestmark = [
    pytest.mark.functional,
    pytest.mark.usefixtures("environment"),
    pytest.mark.wiremock_stubs(
        "cognito/jwks.json",
        "cognito/token_code_ana.json",
        "secretsmanager/client_secret.json",
        "secretsmanager/login_state_secret.json",
        "secretsmanager/origin_verify_current.json",
        "secretsmanager/origin_verify_previous_not_found.json",
    ),
]

_GET_ORIGIN_SECRET = {
    "method": "POST",
    "url": "/",
    "headers": {"X-Amz-Target": {"equalTo": "secretsmanager.GetSecretValue"}},
    "bodyPatterns": [{"equalToJson": {"SecretId": "avila-labs/development/cdk-platform-infra/waf/origin-verify"}, "ignoreExtraElements": True}],
}


def test_only_requests_through_amplify_reach_the_api_when_the_origin_is_enforced(monkeypatch: pytest.MonkeyPatch, wiremock: WireMock) -> None:
    monkeypatch.setenv("ORIGIN_VERIFY_MODE", "enforce")
    login_through_amplify = call_origin_authorizer(load_event("functional", "api_gateway_authorizer_v2_origin_from_amplify"))
    forged_login = call_origin_authorizer(load_event("functional", "api_gateway_authorizer_v2_origin_with_a_forged_origin"))
    signed_in = sign_in()

    through_amplify = call_session_authorizer(load_event_with_cookies("api_gateway_authorizer_v2_session_from_amplify", signed_in.session_cookie))
    forged = call_session_authorizer(load_event_with_cookies("api_gateway_authorizer_v2_session_with_a_forged_origin", signed_in.session_cookie))

    assert login_through_amplify == load_response("functional", "authorizer_allowed_without_context")
    assert forged_login == load_response("functional", "authorizer_forbidden")
    assert_matches(through_amplify, load_response("functional", "authorizer_allowed"))
    assert forged == load_response("functional", "authorizer_forbidden")
    # Each authorizer reads AWSCURRENT and AWSPREVIOUS once, then answers from its cache
    assert wiremock.count_requests(_GET_ORIGIN_SECRET) == 4


def test_with_the_origin_off_a_forged_origin_is_authorized_and_the_secret_never_read(wiremock: WireMock) -> None:
    signed_in = sign_in()

    forged = call_session_authorizer(load_event_with_cookies("api_gateway_authorizer_v2_session_with_a_forged_origin", signed_in.session_cookie))

    assert_matches(forged, load_response("functional", "authorizer_allowed"))
    assert wiremock.count_requests(_GET_ORIGIN_SECRET) == 0
