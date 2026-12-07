from collections.abc import Callable, Iterator

import httpx
import jwt
import pytest

from bff_subscriptions.web.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.identity import IdTokenClaims
from bff_subscriptions.web.domain.model.login_screen import LoginScreen
from bff_subscriptions.web.domain.model.token import TokenSet
from tests.support.cognito import CLIENT_ID, CLIENT_SECRET, COGNITO_ISSUER
from tests.support.containers import WireMock
from tests.support.fixtures import load_json

pytestmark = pytest.mark.integration

_URLS_ONLY = CognitoAuthorizationServerClient(domain="auth.dev.chocala.cloud", client_id=CLIENT_ID)
_REDIRECT_URI = "https://app.dev.chocala.cloud/api/auth/callback"
_ID_TOKENS: dict[str, str] = load_json("integration", "cognito", "id_tokens.json")


@pytest.fixture
def client(wiremock: WireMock) -> Iterator[CognitoAuthorizationServerClient]:
    with httpx.Client() as http:
        yield CognitoAuthorizationServerClient(
            domain="auth.test",
            client_id=CLIENT_ID,
            http=http,
            read_client_secret=lambda: CLIENT_SECRET,
            jwks_client=jwt.PyJWKClient(f"{COGNITO_ISSUER}/.well-known/jwks.json"),
            issuer=COGNITO_ISSUER,
            endpoint_url=wiremock.endpoint,
        )


def test_authorization_url_asks_for_a_pkce_code_with_openid_and_email() -> None:
    assert _URLS_ONLY.build_authorization_url("state-1", "challenge-1", LoginScreen.SIGN_IN, _REDIRECT_URI) == (
        "https://auth.dev.chocala.cloud/oauth2/authorize?response_type=code&client_id=client-1"
        "&redirect_uri=https%3A%2F%2Fapp.dev.chocala.cloud%2Fapi%2Fauth%2Fcallback&scope=openid+email"
        "&state=state-1&code_challenge=challenge-1&code_challenge_method=S256"
    )


def test_sign_up_url_opens_cognito_sign_up_with_the_same_pkce_request() -> None:
    assert _URLS_ONLY.build_authorization_url("state-1", "challenge-1", LoginScreen.SIGN_UP, _REDIRECT_URI) == (
        "https://auth.dev.chocala.cloud/signup?response_type=code&client_id=client-1"
        "&redirect_uri=https%3A%2F%2Fapp.dev.chocala.cloud%2Fapi%2Fauth%2Fcallback&scope=openid+email"
        "&state=state-1&code_challenge=challenge-1&code_challenge_method=S256"
    )


def test_logout_url_returns_to_the_given_logout_uri() -> None:
    assert _URLS_ONLY.build_logout_url("http://localhost:3000") == (
        "https://auth.dev.chocala.cloud/logout?client_id=client-1&logout_uri=http%3A%2F%2Flocalhost%3A3000"
    )


@pytest.mark.parametrize(
    "call",
    [lambda client: client.exchange_code("code-1", "verifier-1", _REDIRECT_URI), lambda client: client.refresh("refresh-1")],
    ids=["exchange", "refresh"],
)
def test_token_calls_need_the_token_endpoint(call: Callable[[CognitoAuthorizationServerClient], object]) -> None:
    with pytest.raises(InternalServerError, match=r"^authorization server client was built without the token endpoint$"):
        call(_URLS_ONLY)


def test_getting_token_claims_needs_the_id_token_keys() -> None:
    with pytest.raises(InternalServerError, match=r"^authorization server client was built without the ID token keys$"):
        _URLS_ONLY.get_token_claims("id-token")


# The stub answers only the exact form and the client's Basic credentials: anything else gets WireMock's 404
@pytest.mark.wiremock_stubs("cognito/token_code_exchange.json")
def test_code_exchange_authenticates_the_client_and_sends_the_verifier_and_the_redirect_uri(client: CognitoAuthorizationServerClient) -> None:
    tokens = client.exchange_code("code-1", "verifier-1", "https://localhost:3001/api/auth/callback")

    assert tokens == TokenSet(id_token="id", refresh_token="refresh")


@pytest.mark.wiremock_stubs("cognito/token_code_exchange.json")
def test_without_an_endpoint_url_the_code_exchange_goes_to_the_token_endpoint_on_the_domain(wiremock: WireMock) -> None:
    # The production path: in AWS no COGNITO_ENDPOINT_URL is set
    with httpx.Client(verify=False) as http:  # noqa: S501 - WireMock's HTTPS listener has a self-signed certificate
        client = CognitoAuthorizationServerClient(
            domain=wiremock.https_host, client_id=CLIENT_ID, http=http, read_client_secret=lambda: CLIENT_SECRET
        )

        tokens = client.exchange_code("code-1", "verifier-1", "https://localhost:3001/api/auth/callback")

    assert tokens == TokenSet(id_token="id", refresh_token="refresh")


@pytest.mark.wiremock_stubs("cognito/token_refresh_without_rotation.json")
def test_refresh_keeps_the_refresh_token_when_cognito_does_not_rotate_it(client: CognitoAuthorizationServerClient) -> None:
    tokens = client.refresh("refresh-1")

    assert tokens == TokenSet(id_token="new-id", refresh_token="refresh-1")


@pytest.mark.wiremock_stubs("cognito/token_invalid_grant.json")
def test_invalid_grant_is_a_rejection(client: CognitoAuthorizationServerClient) -> None:
    with pytest.raises(InternalServerError, match=r"^Cognito answered invalid_grant$"):
        client.exchange_code("used-code", "verifier-1", "https://app.test/api/auth/callback")


@pytest.mark.wiremock_stubs("cognito/token_invalid_client.json")
def test_invalid_client_is_an_error_not_a_rejection(client: CognitoAuthorizationServerClient) -> None:
    with pytest.raises(httpx.HTTPStatusError, match=r"^Client error '400 Bad Request'"):
        client.refresh("refresh-1")


@pytest.mark.wiremock_stubs("cognito/jwks.json")
def test_valid_id_token_yields_its_subject_username_and_email(client: CognitoAuthorizationServerClient) -> None:
    claims = client.get_token_claims(_ID_TOKENS["valid"])

    assert claims == IdTokenClaims(subject="sub-ana", username="ana", email="ana@example.com", email_verified=True)


@pytest.mark.wiremock_stubs("cognito/jwks.json")
@pytest.mark.parametrize(
    ("token", "expected"),
    [("valid", True), ("email_unverified", False), ("email_verified_as_a_string", False)],
    ids=["verified", "unverified", "string-is-not-a-verification"],
)
def test_only_a_true_email_verified_claim_marks_the_email_verified(client: CognitoAuthorizationServerClient, token: str, expected: bool) -> None:
    assert client.get_token_claims(_ID_TOKENS[token]).email_verified is expected


@pytest.mark.wiremock_stubs("cognito/jwks.json")
@pytest.mark.parametrize(
    ("token", "error"),
    [
        ("other_audience", jwt.InvalidAudienceError),
        ("other_issuer", jwt.InvalidIssuerError),
        ("expired", jwt.ExpiredSignatureError),
        ("access_token", jwt.InvalidTokenError),
    ],
    ids=["other-audience", "other-issuer", "expired", "access-token"],
)
def test_untrusted_token_is_refused(client: CognitoAuthorizationServerClient, token: str, error: type[Exception]) -> None:
    with pytest.raises(error, match=r".+"):
        client.get_token_claims(_ID_TOKENS[token])


@pytest.mark.wiremock_stubs("cognito/jwks.json")
@pytest.mark.parametrize("claim", ["cognito:username", "email", "email_verified"])
def test_id_token_without_a_required_claim_is_refused(client: CognitoAuthorizationServerClient, claim: str) -> None:
    token = _ID_TOKENS[f"without_{claim.replace('cognito:', 'cognito_')}"]

    with pytest.raises(jwt.MissingRequiredClaimError, match=rf'^Token is missing the "{claim}" claim$'):
        client.get_token_claims(token)
