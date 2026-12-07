from collections.abc import Iterator
from typing import Any

import boto3
import httpx
import pytest

from bff_subscriptions.web.lambdas import auth_function, origin_authorizer_function, session_authorizer_function
from tests.support.aws import TEST_KEY_ID, TEST_REGION, TEST_SECRET
from tests.support.cognito import CLIENT_ID, COGNITO_ISSUER, USER_POOL_ID
from tests.support.containers import DynamoDbLocal, MotoServer, WireMock

_SECRETS = "arn:aws:secretsmanager:eu-west-1:111111111111:secret:avila-labs/development/cdk-bff-subscriptions"


@pytest.fixture
def environment(monkeypatch: pytest.MonkeyPatch, dynamodb: DynamoDbLocal, wiremock: WireMock, kms: MotoServer, session_key_arn: str) -> None:
    # An SSO profile would win over the fake keys: the emulators only accept these
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    # boto3's default session keeps the credentials it resolved first: each test resolves its own
    monkeypatch.setattr(boto3, "DEFAULT_SESSION", None)
    variables = {
        "AWS_DEFAULT_REGION": TEST_REGION,
        "AWS_ACCESS_KEY_ID": TEST_KEY_ID,
        "AWS_SECRET_ACCESS_KEY": TEST_SECRET,
        "AWS_ENDPOINT_URL_DYNAMODB": dynamodb.endpoint,
        "AWS_ENDPOINT_URL_KMS": kms.endpoint,
        "AWS_ENDPOINT_URL_SECRETS_MANAGER": wiremock.endpoint,
        "SESSIONS_TABLE_NAME": "sessions",
        "IDENTITIES_TABLE_ARN": dynamodb.table("identities").table_arn,
        "SESSION_KEY_ARN": session_key_arn,
        "LOGIN_STATE_SECRET_ARN": f"{_SECRETS}/login-state-secret-Ef34Gh",
        "COGNITO_CLIENT_SECRET_ARN": f"{_SECRETS}/cognito/client-secret-Ab12Cd",
        "COGNITO_DOMAIN": "auth.test",
        "COGNITO_ENDPOINT_URL": wiremock.endpoint,
        "COGNITO_ISSUER_URL": COGNITO_ISSUER,
        "COGNITO_USER_POOL_ID": USER_POOL_ID,
        "COGNITO_CLIENT_ID": CLIENT_ID,
        "COGNITO_REDIRECT_URI": "https://app.test/api/auth/callback",
        "COGNITO_LOGOUT_URI": "https://landing.test",
        "COGNITO_EXTRA_REDIRECT_URIS": "https://localhost:3001/api/auth/callback",
        "COGNITO_EXTRA_LOGOUT_URIS": "http://localhost:3000",
        "ORIGIN_VERIFY_MODE": "off",
        "ORIGIN_VERIFY_SECRET_NAME": "avila-labs/development/cdk-platform-infra/waf/origin-verify",
    }
    for name, value in variables.items():
        monkeypatch.setenv(name, value)


@pytest.fixture(autouse=True)
def fresh_wiring(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    # Each handler caches its ports for the life of the process; each test wires from its own environment
    http_clients = _track_http_clients(monkeypatch)
    _clear_wiring()
    yield
    for http_client in http_clients:
        http_client.close()
    _clear_wiring()


def _track_http_clients(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Client]:
    # A Lambda keeps its HTTP client open for its whole life; a test closes the ones it made
    http_clients: list[httpx.Client] = []

    class TrackedClient(httpx.Client):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            http_clients.append(self)

    monkeypatch.setattr(httpx, "Client", TrackedClient)
    return http_clients


def _clear_wiring() -> None:
    auth_function._get_dynamodb.cache_clear()
    auth_function._get_secrets.cache_clear()
    auth_function._build_start_login_port.cache_clear()
    auth_function._build_complete_login_port.cache_clear()
    auth_function._build_get_session_port.cache_clear()
    auth_function._build_refresh_session_port.cache_clear()
    auth_function._build_logout_port.cache_clear()
    auth_function._build_get_identity_port.cache_clear()
    session_authorizer_function._get_secrets.cache_clear()
    session_authorizer_function._build_authorize_session_port.cache_clear()
    session_authorizer_function._build_verify_origin_port.cache_clear()
    origin_authorizer_function._build_verify_origin_port.cache_clear()
