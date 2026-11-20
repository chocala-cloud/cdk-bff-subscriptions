from collections.abc import Iterator

import boto3
import pytest
from moto import mock_aws

from bff_subscriptions.web.adapter.outbound.secretsmanager.login_state_secret import get_login_state_secret

pytestmark = pytest.mark.integration


@pytest.fixture
def secret_arn(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")
    with mock_aws():
        secrets = boto3.client("secretsmanager")
        yield secrets.create_secret(Name="avila-labs/development/cdk-bff-subscriptions/login-state-secret", SecretString="secret-1")["ARN"]


def test_login_state_secret_is_read_from_secrets_manager(secret_arn: str) -> None:
    assert get_login_state_secret(secret_arn) == "secret-1"


def test_a_binary_secret_is_rejected(secret_arn: str) -> None:
    binary_arn = boto3.client("secretsmanager").create_secret(Name="binary-secret", SecretBinary=b"\x00\x01")["ARN"]

    with pytest.raises(TypeError, match=r"^secret .+ does not hold a string$"):
        get_login_state_secret(binary_arn)
