import base64
import time
from collections.abc import Iterator
from typing import Any
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from pytest_httpserver import HTTPServer

from bff_subscriptions.web.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.identity import IdTokenClaims

pytestmark = pytest.mark.integration

_COGNITO_OAUTH2_URL = "https://auth.test/oauth2/token"
_ISSUER = "https://cognito-idp.eu-west-1.amazonaws.com/eu-west-1_test"
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def cognito() -> Iterator[respx.MockRouter]:
    with respx.mock(assert_all_called=False) as router:
        yield router


@pytest.fixture
def client(httpserver: HTTPServer) -> CognitoAuthorizationServerClient:
    jwk = RSAAlgorithm.to_jwk(_KEY.public_key(), as_dict=True) | {"kid": "key-1", "alg": "RS256", "use": "sig"}
    httpserver.expect_request("/.well-known/jwks.json").respond_with_json({"keys": [jwk]})
    return CognitoAuthorizationServerClient(
        domain="auth.test",
        client_id="client-1",
        http=httpx.Client(),
        read_client_secret=lambda: "secret-1",
        jwks_client=jwt.PyJWKClient(httpserver.url_for("/.well-known/jwks.json")),
        issuer=_ISSUER,
    )


def _sign(*, without: str | None = None, **overrides: Any) -> str:
    now = int(time.time())
    claims = {
        "iss": _ISSUER,
        "aud": "client-1",
        "sub": "sub-ana",
        "cognito:username": "ana",
        "token_use": "id",
        "email": "ana@avila-labs.dev",
        "email_verified": True,
        "iat": now,
        "exp": now + 3600,
    }
    claims |= overrides
    claims.pop(without or "", None)
    return jwt.encode(claims, _KEY, algorithm="RS256", headers={"kid": "key-1"})


def test_code_exchange_authenticates_the_client_and_sends_the_verifier_and_the_redirect_uri(
    cognito: respx.MockRouter, client: CognitoAuthorizationServerClient
) -> None:
    route = cognito.post(_COGNITO_OAUTH2_URL).respond(200, json={"id_token": "id", "refresh_token": "refresh", "access_token": "access"})

    tokens = client.exchange_code("code-1", "verifier-1", "https://localhost:3001/api/auth/callback")

    request = route.calls.last.request
    assert request.headers["Authorization"] == "Basic " + base64.b64encode(b"client-1:secret-1").decode()
    assert parse_qs(request.content.decode()) == {
        "client_id": ["client-1"],
        "grant_type": ["authorization_code"],
        "code": ["code-1"],
        "redirect_uri": ["https://localhost:3001/api/auth/callback"],
        "code_verifier": ["verifier-1"],
    }
    assert (tokens.id_token, tokens.refresh_token) == ("id", "refresh")


def test_refresh_keeps_the_refresh_token_when_cognito_does_not_rotate_it(cognito: respx.MockRouter, client: CognitoAuthorizationServerClient) -> None:
    cognito.post(_COGNITO_OAUTH2_URL).respond(200, json={"id_token": "new-id", "access_token": "access"})

    tokens = client.refresh("refresh-1")

    assert (tokens.id_token, tokens.refresh_token) == ("new-id", "refresh-1")


def test_invalid_grant_is_a_rejection(cognito: respx.MockRouter, client: CognitoAuthorizationServerClient) -> None:
    cognito.post(_COGNITO_OAUTH2_URL).respond(400, json={"error": "invalid_grant"})

    with pytest.raises(InternalServerError, match=r"^Cognito answered invalid_grant$"):
        client.exchange_code("used-code", "verifier-1", "https://app.test/api/auth/callback")


def test_invalid_client_is_an_error_not_a_rejection(cognito: respx.MockRouter, client: CognitoAuthorizationServerClient) -> None:
    cognito.post(_COGNITO_OAUTH2_URL).respond(400, json={"error": "invalid_client"})

    with pytest.raises(httpx.HTTPStatusError, match=r"^Client error '400 Bad Request'"):
        client.refresh("refresh-1")


def test_valid_id_token_yields_its_subject_username_and_email(client: CognitoAuthorizationServerClient) -> None:
    assert client.get_token_claims(_sign()) == IdTokenClaims(subject="sub-ana", username="ana", email="ana@avila-labs.dev", email_verified=True)


@pytest.mark.parametrize(
    ("email_verified", "expected"),
    [(True, True), (False, False), ("true", False)],
    ids=["verified", "unverified", "string-is-not-a-verification"],
)
def test_only_a_true_email_verified_claim_marks_the_email_verified(
    client: CognitoAuthorizationServerClient, email_verified: object, expected: bool
) -> None:
    assert client.get_token_claims(_sign(email_verified=email_verified)).email_verified is expected


@pytest.mark.parametrize(
    ("overrides", "error"),
    [
        ({"aud": "another-client"}, jwt.InvalidAudienceError),
        ({"iss": "https://evil.test"}, jwt.InvalidIssuerError),
        ({"exp": 1}, jwt.ExpiredSignatureError),
        ({"token_use": "access"}, jwt.InvalidTokenError),
    ],
    ids=["other-audience", "other-issuer", "expired", "access-token"],
)
def test_untrusted_token_is_refused(client: CognitoAuthorizationServerClient, overrides: dict[str, Any], error: type[Exception]) -> None:
    with pytest.raises(error, match=r".+"):
        client.get_token_claims(_sign(**overrides))


@pytest.mark.parametrize("claim", ["cognito:username", "email", "email_verified"])
def test_id_token_without_a_required_claim_is_refused(client: CognitoAuthorizationServerClient, claim: str) -> None:
    with pytest.raises(jwt.MissingRequiredClaimError, match=rf'^Token is missing the "{claim}" claim$'):
        client.get_token_claims(_sign(without=claim))
