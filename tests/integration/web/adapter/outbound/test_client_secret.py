from collections.abc import Iterator

import boto3
import pytest
from moto import mock_aws

from bff_subscriptions.web.adapter.outbound.secretsmanager.client_secret import get_client_secret

pytestmark = pytest.mark.integration


@pytest.fixture
def secret_arn(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")
    with mock_aws():
        secrets = boto3.client("secretsmanager")
        yield secrets.create_secret(Name="avila-labs/development/cdk-bff-subscriptions/cognito/client-secret", SecretString="secret-1")["ARN"]


def test_client_secret_is_read_from_secrets_manager(secret_arn: str) -> None:
    assert get_client_secret(secret_arn) == "secret-1"
