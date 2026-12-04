from datetime import UTC, datetime, timedelta

import pytest

from bff_subscriptions.web.adapter.outbound.secretsmanager.secrets_manager_origin_secret_client import SecretsManagerOriginSecretClient
from tests.support.aws import create_secrets_manager_client
from tests.support.containers import WireMock

pytestmark = pytest.mark.integration

_SECRET_NAME = "avila-labs/development/cdk-platform-infra/waf/origin-verify"  # noqa: S105 - a name, not a secret
_NOW = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
_GET_SECRET_VALUE = {"method": "POST", "url": "/", "headers": {"X-Amz-Target": {"equalTo": "secretsmanager.GetSecretValue"}}}


def _client(wiremock: WireMock, *times: datetime) -> SecretsManagerOriginSecretClient:
    return SecretsManagerOriginSecretClient(
        secretsmanager=create_secrets_manager_client(wiremock.endpoint), secret_name=_SECRET_NAME, clock=iter(times).__next__
    )


@pytest.mark.wiremock_stubs("secretsmanager/origin_verify_current.json", "secretsmanager/origin_verify_previous.json")
def test_origin_secrets_are_the_current_and_the_previous_version(wiremock: WireMock) -> None:
    assert _client(wiremock, _NOW).read_origin_secrets() == ("origin-secret-current", "origin-secret-previous")


@pytest.mark.wiremock_stubs("secretsmanager/origin_verify_current.json", "secretsmanager/origin_verify_previous_not_found.json")
def test_origin_secrets_are_only_the_current_version_before_the_first_rotation(wiremock: WireMock) -> None:
    assert _client(wiremock, _NOW).read_origin_secrets() == ("origin-secret-current",)


@pytest.mark.wiremock_stubs("secretsmanager/origin_verify_current.json", "secretsmanager/origin_verify_previous_not_found.json")
def test_origin_secrets_and_their_absence_are_cached_for_five_minutes(wiremock: WireMock) -> None:
    client = _client(wiremock, _NOW, _NOW + timedelta(minutes=4, seconds=59))

    client.read_origin_secrets()
    cached = client.read_origin_secrets()

    assert (cached, wiremock.count_requests(_GET_SECRET_VALUE)) == (("origin-secret-current",), 2)


@pytest.mark.wiremock_stubs("secretsmanager/origin_verify_current.json", "secretsmanager/origin_verify_previous_not_found.json")
def test_origin_secrets_are_read_again_after_five_minutes(wiremock: WireMock) -> None:
    client = _client(wiremock, _NOW, _NOW + timedelta(minutes=5))

    client.read_origin_secrets()
    client.read_origin_secrets()

    assert wiremock.count_requests(_GET_SECRET_VALUE) == 4
