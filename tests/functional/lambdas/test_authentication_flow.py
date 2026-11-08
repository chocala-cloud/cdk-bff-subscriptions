import base64
import hashlib
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlsplit

import boto3
import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from moto import mock_aws
from mypy_boto3_dynamodb.service_resource import Table
from pytest_httpserver import HTTPServer

from bff_subscriptions.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
from bff_subscriptions.config.app_config import MissingConfigError
from bff_subscriptions.lambdas import callback_function, login_function
from tests.support.events import load_event
from tests.support.stubs import create_lambda_context

pytestmark = pytest.mark.functional

_CLIENT_ID = "client-1"
_USER_POOL_ID = "eu-west-1_test"
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_FUNCTIONS = (login_function, callback_function)


@dataclass
class FakeCognito:
    issuer: str
    challenges: dict[str, str] = field(default_factory=dict)

    def answer_token_request(self, request: httpx.Request) -> httpx.Response:
        form = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        if form["grant_type"] == "authorization_code":
            # Cognito's own PKCE check: the verifier from the login cookie must hash to the challenge it was given
            assert _build_code_challenge(form["code_verifier"]) == self.challenges.pop(form["code"])
        return httpx.Response(200, json={"id_token": self._sign_id_token(), "access_token": "access", "refresh_token": "refresh"})

    def _sign_id_token(self) -> str:
        now = int(time.time())
        claims = {
            "iss": self.issuer,
            "aud": _CLIENT_ID,
            "sub": "sub-ana",
            "cognito:username": "ana",
            "token_use": "id",
            "iat": now,
            "exp": now + 3600,
        }
        return jwt.encode(claims, _KEY, algorithm="RS256", headers={"kid": "key-1"})


@dataclass
class Platform:
    cognito: FakeCognito
    identities: Table


@pytest.fixture
def platform(monkeypatch: pytest.MonkeyPatch, httpserver: HTTPServer) -> Iterator[Platform]:
    issuer = httpserver.url_for(f"/{_USER_POOL_ID}")
    jwk = RSAAlgorithm.to_jwk(_KEY.public_key(), as_dict=True) | {"kid": "key-1", "alg": "RS256", "use": "sig"}
    httpserver.expect_request(f"/{_USER_POOL_ID}/.well-known/jwks.json").respond_with_json({"keys": [jwk]})
    cognito = FakeCognito(issuer=issuer)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")

    with mock_aws(), respx.mock(assert_all_called=False) as router:
        router.post("https://auth.test/oauth2/token").mock(side_effect=cognito.answer_token_request)
        identities = _create_identities_table()
        for name, value in {
            "SESSIONS_TABLE_NAME": _create_sessions_table(),
            "SESSION_KEY_ARN": boto3.client("kms").create_key()["KeyMetadata"]["Arn"],
            "COGNITO_DOMAIN": "auth.test",
            "COGNITO_ISSUER_URL": issuer,
            "COGNITO_USER_POOL_ID": _USER_POOL_ID,
            "COGNITO_CLIENT_ID": _CLIENT_ID,
            "COGNITO_CLIENT_SECRET_ARN": boto3.client("secretsmanager").create_secret(Name="client-secret", SecretString="secret-1")["ARN"],
            "COGNITO_REDIRECT_URI": "https://app.test/api/auth/callback",
            "COGNITO_LOGOUT_URI": "https://landing.test",
            "IDENTITIES_TABLE_ARN": identities.table_arn,
            "CREATE_IDENTITY_FUNCTION_ARN": "arn:aws:lambda:eu-west-1:123456789012:function:modulith-core-identity-create-identity",
        }.items():
            monkeypatch.setenv(name, value)
        for function in _FUNCTIONS:
            function._build_port.cache_clear()
        yield Platform(cognito=cognito, identities=identities)
    for function in _FUNCTIONS:
        function._build_port.cache_clear()


def _create_sessions_table() -> str:
    table = boto3.resource("dynamodb").create_table(
        TableName="sessions",
        KeySchema=[{"AttributeName": "sessionId", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "sessionId", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    return table.name


def _create_identities_table() -> Table:
    table = boto3.resource("dynamodb").create_table(
        TableName="identities",
        KeySchema=[{"AttributeName": "providerSubject", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "providerSubject", "AttributeType": "S"}, {"AttributeName": "identityId", "AttributeType": "S"}],
        GlobalSecondaryIndexes=[
            {
                "IndexName": "byIdentityId",
                "KeySchema": [{"AttributeName": "identityId", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "INCLUDE", "NonKeyAttributes": ["personId", "status"]},
            }
        ],
        BillingMode="PAY_PER_REQUEST",
    )
    table.put_item(Item={"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana", "identityId": "identity-ana", "username": "ana", "status": "active"})
    return table


def _event(name: str, *, cookies: list[str] | None = None, query: dict[str, str] | None = None) -> dict[str, Any]:
    event = load_event("functional", name)
    event["cookies"] = cookies or []
    if query is not None:
        event["queryStringParameters"] = query
    return event


def _cookie(set_cookie: str) -> str:
    return set_cookie.split(";", 1)[0]


def test_a_person_logs_in_and_gets_a_session(platform: Platform) -> None:
    context = create_lambda_context()

    login = login_function.handler(_event("login"), context)
    authorize = parse_qs(urlsplit(login["headers"]["Location"]).query)
    platform.cognito.challenges["code-1"] = authorize["code_challenge"][0]

    callback = callback_function.handler(
        _event("callback", cookies=[_cookie(login["cookies"][0])], query={"code": "code-1", "state": authorize["state"][0]}), context
    )

    assert (callback["statusCode"], callback["headers"]["Location"]) == (302, "/invite/abc")
    assert callback["cookies"][1] == "__Host-avl-login=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax"
    cookie_name, _, session_id = _cookie(callback["cookies"][0]).partition("=")
    stored = DynamoDbSessionRepository(table=boto3.resource("dynamodb").Table("sessions")).find(session_id)
    assert stored is not None
    assert (cookie_name, stored.identity_id, stored.person_id) == ("__Host-avl-session", "identity-ana", None)


def test_login_without_its_session_key_fails_while_wiring(platform: Platform, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SESSION_KEY_ARN")

    with pytest.raises(MissingConfigError, match=r"^environment variable SESSION_KEY_ARN is not set$"):
        login_function.handler(_event("login"), create_lambda_context())


def _build_code_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
