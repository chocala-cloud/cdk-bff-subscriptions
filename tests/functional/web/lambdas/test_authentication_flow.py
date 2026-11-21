import base64
import hashlib
import json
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

from bff_subscriptions.auth.adapter.outbound.dynamodb.dynamodb_identity_client import to_person_id
from bff_subscriptions.web.config.app_config import MissingConfigError
from bff_subscriptions.web.lambdas import auth_function
from tests.support.events import load_event
from tests.support.tables import create_table_from_data_stack
from tests.support.web.stubs import create_lambda_context

pytestmark = pytest.mark.functional

_CLIENT_ID = "client-1"
_USER_POOL_ID = "eu-west-1_test"
_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_PORT_BUILDERS = (
    auth_function._build_start_login_port,
    auth_function._build_complete_login_port,
    auth_function._build_get_session_port,
    auth_function._build_refresh_session_port,
    auth_function._build_logout_port,
    auth_function._build_get_identity_port,
)
_CACHED_BUILDERS = (auth_function._get_dynamodb, *_PORT_BUILDERS)


@dataclass
class FakeCognito:
    issuer: str
    email: str = "ana@example.com"
    authorizations: dict[str, tuple[str, str]] = field(default_factory=dict)

    def issue_code(self, code: str, authorize: dict[str, list[str]]) -> None:
        self.authorizations[code] = (authorize["code_challenge"][0], authorize["redirect_uri"][0])

    def answer_token_request(self, request: httpx.Request) -> httpx.Response:
        form = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        if form["grant_type"] == "authorization_code":
            # Cognito's own checks: the verifier hashes to the challenge, and the redirect_uri is the authorize one
            assert (_build_code_challenge(form["code_verifier"]), form["redirect_uri"]) == self.authorizations.pop(form["code"])
        return httpx.Response(200, json={"id_token": self._sign_id_token(), "access_token": "access", "refresh_token": "refresh"})

    def _sign_id_token(self) -> str:
        now = int(time.time())
        claims = {
            "iss": self.issuer,
            "aud": _CLIENT_ID,
            "sub": "sub-ana",
            "cognito:username": "ana",
            "token_use": "id",
            "email": self.email,
            "email_verified": True,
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
            "LOGIN_STATE_SECRET_ARN": boto3.client("secretsmanager").create_secret(Name="login-state-secret", SecretString="secret-2")["ARN"],
            "SESSION_KEY_ARN": boto3.client("kms").create_key()["KeyMetadata"]["Arn"],
            "COGNITO_DOMAIN": "auth.test",
            "COGNITO_ISSUER_URL": issuer,
            "COGNITO_USER_POOL_ID": _USER_POOL_ID,
            "COGNITO_CLIENT_ID": _CLIENT_ID,
            "COGNITO_CLIENT_SECRET_ARN": boto3.client("secretsmanager").create_secret(Name="client-secret", SecretString="secret-1")["ARN"],
            "COGNITO_REDIRECT_URI": "https://app.test/api/auth/callback",
            "COGNITO_LOGOUT_URI": "https://landing.test",
            "COGNITO_EXTRA_REDIRECT_URIS": "https://localhost:3001/api/auth/callback",
            "COGNITO_EXTRA_LOGOUT_URIS": "http://localhost:3000",
            "IDENTITIES_TABLE_ARN": identities.table_arn,
        }.items():
            monkeypatch.setenv(name, value)
        for builder in _CACHED_BUILDERS:
            builder.cache_clear()
        yield Platform(cognito=cognito, identities=identities)
    for builder in _CACHED_BUILDERS:
        builder.cache_clear()


def _create_sessions_table() -> str:
    table = boto3.resource("dynamodb").create_table(
        TableName="sessions",
        KeySchema=[{"AttributeName": "sessionId", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "sessionId", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )
    return table.name


def _create_identities_table() -> Table:
    table = create_table_from_data_stack(boto3.resource("dynamodb"), "IdentitiesTable")
    table.put_item(Item={"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana", "identityId": "identity-ana", "username": "ana", "status": "active"})
    return table


def _event(name: str, *, cookies: list[str] | None = None, query: dict[str, str] | None = None, forwarded_host: str | None = None) -> dict[str, Any]:
    event = load_event("functional", name)
    event["cookies"] = cookies or []
    if query is not None:
        event["queryStringParameters"] = query
    if forwarded_host is not None:
        event["headers"]["x-forwarded-host"] = forwarded_host
    return event


def _cookie(set_cookie: str) -> str:
    return set_cookie.split(";", 1)[0]


def _log_in(platform: Platform) -> str:
    context = create_lambda_context()
    login = auth_function.handler(_event("login"), context)
    authorize = parse_qs(urlsplit(login["headers"]["Location"]).query)
    platform.cognito.issue_code("code-1", authorize)
    callback = auth_function.handler(
        _event("callback", cookies=[_cookie(login["cookies"][0])], query={"code": "code-1", "state": authorize["state"][0]}), context
    )
    return _cookie(callback["cookies"][0])


def _read_identity(identity_id: str = "identity-ana") -> dict[str, Any]:
    event = _event("identities_me")
    event["requestContext"]["authorizer"]["lambda"]["identityId"] = identity_id
    return auth_function.handler(event, create_lambda_context())


def test_a_person_logs_in_reads_the_session_refreshes_and_logs_out(platform: Platform) -> None:
    context = create_lambda_context()

    login = auth_function.handler(_event("login"), context)
    authorize = parse_qs(urlsplit(login["headers"]["Location"]).query)
    platform.cognito.issue_code("code-1", authorize)

    callback = auth_function.handler(
        _event("callback", cookies=[_cookie(login["cookies"][0])], query={"code": "code-1", "state": authorize["state"][0]}), context
    )
    first_session_cookie = _cookie(callback["cookies"][0])
    assert (callback["statusCode"], callback["headers"]["Location"]) == (302, "/invite/abc")
    assert callback["cookies"][1] == "__Host-avl-login=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"

    session = auth_function.handler(_event("session", cookies=[first_session_cookie]), context)
    body = json.loads(session["body"])
    assert (session["statusCode"], body["identityId"], body["personId"]) == (200, "identity-ana", None)

    platform.identities.update_item(
        Key={"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana"},
        UpdateExpression="SET personId = :p",
        ExpressionAttributeValues={":p": "person-ana"},
    )
    refresh = auth_function.handler(_event("refresh", cookies=[first_session_cookie]), context)
    rotated_session_cookie = _cookie(refresh["cookies"][0])
    assert (refresh["statusCode"], json.loads(refresh["body"])["personId"]) == (200, "person-ana")
    assert rotated_session_cookie != first_session_cookie
    assert auth_function.handler(_event("session", cookies=[first_session_cookie]), context)["statusCode"] == 401
    assert auth_function.handler(_event("session", cookies=[rotated_session_cookie]), context)["statusCode"] == 200

    logout = auth_function.handler(_event("logout", cookies=[rotated_session_cookie]), context)
    assert logout["statusCode"] == 302
    assert logout["headers"]["Location"] == "https://auth.test/logout?client_id=client-1&logout_uri=https%3A%2F%2Flanding.test"
    assert auth_function.handler(_event("session", cookies=[rotated_session_cookie]), context)["statusCode"] == 401


def test_a_person_signs_in_and_out_from_the_local_web(platform: Platform) -> None:
    context = create_lambda_context()

    login = auth_function.handler(_event("login", forwarded_host="localhost:3001"), context)
    authorize = parse_qs(urlsplit(login["headers"]["Location"]).query)
    platform.cognito.issue_code("code-1", authorize)
    callback = auth_function.handler(
        _event("callback", cookies=[_cookie(login["cookies"][0])], query={"code": "code-1", "state": authorize["state"][0]}), context
    )
    logout = auth_function.handler(_event("logout", cookies=[_cookie(callback["cookies"][0])], forwarded_host="localhost:3001"), context)

    assert authorize["redirect_uri"] == ["https://localhost:3001/api/auth/callback"]
    assert (callback["statusCode"], callback["headers"]["Location"]) == (302, "/invite/abc")
    assert logout["headers"]["Location"] == "https://auth.test/logout?client_id=client-1&logout_uri=http%3A%2F%2Flocalhost%3A3000"


def test_a_login_from_an_unlisted_host_returns_to_the_app(platform: Platform) -> None:
    login = auth_function.handler(_event("login", forwarded_host="evil.test"), create_lambda_context())

    assert parse_qs(urlsplit(login["headers"]["Location"]).query)["redirect_uri"] == ["https://app.test/api/auth/callback"]


def test_a_first_login_creates_the_identity_and_its_person_id_in_the_auth_function(platform: Platform) -> None:
    provider_subject = {"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana"}
    platform.identities.delete_item(Key=provider_subject)
    context = create_lambda_context()
    login = auth_function.handler(_event("login"), context)
    authorize = parse_qs(urlsplit(login["headers"]["Location"]).query)
    platform.cognito.issue_code("code-1", authorize)

    callback = auth_function.handler(
        _event("callback", cookies=[_cookie(login["cookies"][0])], query={"code": "code-1", "state": authorize["state"][0]}), context
    )

    session = json.loads(auth_function.handler(_event("session", cookies=[_cookie(callback["cookies"][0])]), context)["body"])
    identity_id = platform.identities.get_item(Key=provider_subject)["Item"]["identityId"]
    assert (session["identityId"], session["personId"]) == (identity_id, to_person_id(str(identity_id)))


def test_the_identity_screen_reads_the_email_stored_at_login(platform: Platform) -> None:
    _log_in(platform)

    identity = _read_identity()

    assert (identity["statusCode"], json.loads(identity["body"])) == (
        200,
        {"identityId": "identity-ana", "personId": None, "email": "ana@example.com"},
    )


def test_a_first_login_stores_the_email_of_the_id_token(platform: Platform) -> None:
    provider_subject = {"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana"}
    platform.identities.delete_item(Key=provider_subject)

    _log_in(platform)

    item = platform.identities.get_item(Key=provider_subject)["Item"]
    assert (item["email"], item["emailVerified"]) == ("ana@example.com", True)
    assert json.loads(_read_identity(str(item["identityId"]))["body"])["email"] == "ana@example.com"


def test_refresh_stores_the_email_cognito_has_now(platform: Platform) -> None:
    session_cookie = _log_in(platform)
    platform.cognito.email = "ana@new.example"

    auth_function.handler(_event("refresh", cookies=[session_cookie]), create_lambda_context())

    assert json.loads(_read_identity()["body"])["email"] == "ana@new.example"


def test_an_identity_without_a_stored_email_is_not_found(platform: Platform) -> None:
    identity = _read_identity()

    assert (identity["statusCode"], json.loads(identity["body"])) == (404, {"message": "identity not found"})


def test_sign_up_sends_the_person_to_cognito_sign_up_with_the_pkce_request(platform: Platform) -> None:
    login = auth_function.handler(_event("login", query={"screen": "signup"}), create_lambda_context())

    location = urlsplit(login["headers"]["Location"])
    assert (login["statusCode"], location.netloc, location.path) == (302, "auth.test", "/signup")
    assert set(parse_qs(location.query)) == {
        "response_type",
        "client_id",
        "redirect_uri",
        "scope",
        "state",
        "code_challenge",
        "code_challenge_method",
    }


@pytest.mark.parametrize(
    ("event_name", "builder_name"),
    [
        ("login", "_build_start_login_port"),
        ("callback", "_build_complete_login_port"),
        ("session", "_build_get_session_port"),
        ("refresh", "_build_refresh_session_port"),
        ("logout", "_build_logout_port"),
        ("identities_me", "_build_get_identity_port"),
    ],
)
def test_each_route_builds_only_its_own_port(platform: Platform, event_name: str, builder_name: str) -> None:
    auth_function.handler(_event(event_name), create_lambda_context())

    assert [builder.__name__ for builder in _PORT_BUILDERS if builder.cache_info().currsize] == [builder_name]


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", "/auth/unknown"), ("GET", "/auth/logout"), ("POST", "/v1/identities/me")],
    ids=["unknown-path", "wrong-method", "wrong-method-on-identity"],
)
def test_a_request_outside_the_six_routes_is_not_found_and_builds_nothing(platform: Platform, method: str, path: str) -> None:
    event = _event("session")
    event["rawPath"] = path
    event["requestContext"]["http"]["method"] = method

    response = auth_function.handler(event, create_lambda_context())

    assert response["statusCode"] == 404
    assert [builder.__name__ for builder in _CACHED_BUILDERS if builder.cache_info().currsize] == []


def test_login_without_its_login_state_secret_fails_while_wiring(platform: Platform, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOGIN_STATE_SECRET_ARN")

    with pytest.raises(MissingConfigError, match=r"^environment variable LOGIN_STATE_SECRET_ARN is not set$"):
        auth_function.handler(_event("login"), create_lambda_context())


def _build_code_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
