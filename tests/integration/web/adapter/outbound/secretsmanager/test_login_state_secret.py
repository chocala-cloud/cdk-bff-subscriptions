import pytest
from aws_lambda_powertools.utilities.parameters import SecretsProvider

from bff_subscriptions.web.adapter.outbound.secretsmanager.login_state_secret import get_login_state_secret
from tests.support.aws import create_secrets_manager_client
from tests.support.containers import WireMock

pytestmark = pytest.mark.integration

_SECRET_ARN = "arn:aws:secretsmanager:eu-west-1:111111111111:secret:avila-labs/development/cdk-bff-subscriptions/login-state-secret-Ef34Gh"  # noqa: S105 - an ARN, not a secret
_BINARY_SECRET_ARN = "arn:aws:secretsmanager:eu-west-1:111111111111:secret:avila-labs/development/cdk-bff-subscriptions/binary-secret-Ij56Kl"  # noqa: S105 - an ARN, not a secret


@pytest.fixture
def secrets(wiremock: WireMock) -> SecretsProvider:
    return SecretsProvider(boto3_client=create_secrets_manager_client(wiremock.endpoint))


@pytest.mark.wiremock_stubs("secretsmanager/login_state_secret.json")
def test_login_state_secret_is_read_from_secrets_manager(secrets: SecretsProvider) -> None:
    assert get_login_state_secret(secrets, _SECRET_ARN) == "secret-2"


@pytest.mark.wiremock_stubs("secretsmanager/binary_secret.json")
def test_a_binary_secret_is_rejected(secrets: SecretsProvider) -> None:
    with pytest.raises(TypeError, match=r"^secret .+/binary-secret-Ij56Kl does not hold a string$"):
        get_login_state_secret(secrets, _BINARY_SECRET_ARN)
