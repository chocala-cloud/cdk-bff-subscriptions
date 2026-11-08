import base64
import hashlib
from collections.abc import Iterator
from urllib.parse import parse_qs, urlsplit

import boto3
import pytest
from moto import mock_aws

from bff_subscriptions.adapter.outbound.kms.kms_encryption_client import KmsEncryptionClient
from bff_subscriptions.config.app_config import MissingConfigError
from bff_subscriptions.lambdas import login_function
from tests.support.events import load_event
from tests.support.stubs import create_lambda_context

pytestmark = pytest.mark.functional


@pytest.fixture
def session_key_arn(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")
    with mock_aws():
        key_arn = boto3.client("kms").create_key()["KeyMetadata"]["Arn"]
        for name, value in {
            "SESSION_KEY_ARN": key_arn,
            "COGNITO_DOMAIN": "auth.test",
            "COGNITO_CLIENT_ID": "client-1",
            "COGNITO_REDIRECT_URI": "https://app.test/api/auth/callback",
            "COGNITO_LOGOUT_URI": "https://landing.test",
        }.items():
            monkeypatch.setenv(name, value)
        login_function._build_port.cache_clear()
        yield key_arn
    login_function._build_port.cache_clear()


def test_login_sends_the_browser_to_cognito_with_its_login_state_in_a_cookie(session_key_arn: str) -> None:
    response = login_function.handler(load_event("functional", "login"), create_lambda_context())

    location = urlsplit(response["headers"]["Location"])
    query = {name: values[0] for name, values in parse_qs(location.query).items()}
    cookie_name, _, encrypted = response["cookies"][0].split(";", 1)[0].partition("=")
    login_state = KmsEncryptionClient(kms=boto3.client("kms"), key_arn=session_key_arn).decrypt_login_state(encrypted)
    assert (response["statusCode"], location.netloc, location.path) == (302, "auth.test", "/oauth2/authorize")
    assert query == {
        "response_type": "code",
        "client_id": "client-1",
        "redirect_uri": "https://app.test/api/auth/callback",
        "scope": "openid email",
        "state": login_state.state,
        "code_challenge": _build_code_challenge(login_state.code_verifier),
        "code_challenge_method": "S256",
    }
    assert (cookie_name, login_state.return_to) == ("__Host-avl-login", "/invite/abc")


def test_login_without_its_session_key_fails_while_wiring(session_key_arn: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SESSION_KEY_ARN")

    with pytest.raises(MissingConfigError, match=r"^environment variable SESSION_KEY_ARN is not set$"):
        login_function.handler(load_event("functional", "login"), create_lambda_context())


def _build_code_challenge(code_verifier: str) -> str:
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
