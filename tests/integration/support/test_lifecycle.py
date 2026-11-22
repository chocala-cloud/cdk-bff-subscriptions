from typing import TYPE_CHECKING

import httpx
import pytest
from botocore.exceptions import ClientError

from tests.support.aws import create_kms_client, create_secrets_manager_client
from tests.support.containers import WIREMOCK_HOST_PORT, DynamoDbLocal, MotoServer, WireMock
from tests.support.fixtures import build_fixture_path, load_json

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

pytestmark = pytest.mark.integration

_CLIENT_SECRET_ARN = "arn:aws:secretsmanager:eu-west-1:111111111111:secret:avila-labs/development/cdk-bff-subscriptions/cognito/client-secret-Ab12Cd"  # noqa: S105 - an ARN, not a secret


@pytest.mark.dynamodb_items("identities", "leo.json")
def test_dynamodb_items_are_in_the_table_when_the_test_starts(identities_table: Table) -> None:
    items = identities_table.scan()["Items"]

    assert items == load_json("integration", "dynamodb", "identities", "leo.json")


def test_reset_empties_every_table(dynamodb: DynamoDbLocal) -> None:
    dynamodb.load_items("identities", build_fixture_path("integration", "dynamodb", "identities", "leo.json"))

    dynamodb.reset()

    assert [dynamodb.table(name).scan()["Items"] for name in ("sessions", "identities", "modulith_identities")] == [[], [], []]


def test_load_items_of_a_missing_file_fails_with_its_path(dynamodb: DynamoDbLocal) -> None:
    missing = build_fixture_path("integration", "dynamodb", "identities", "nobody.json")

    with pytest.raises(FileNotFoundError, match=r"identities/nobody\.json"):
        dynamodb.load_items("identities", missing)


def test_load_items_of_an_invalid_item_fails_with_its_path(dynamodb: DynamoDbLocal) -> None:
    invalid = build_fixture_path("integration", "dynamodb", "identities", "without_key.json")

    with pytest.raises(ClientError, match=r"identities/without_key\.json"):
        dynamodb.load_items("identities", invalid)


def test_load_stubs_of_a_rejected_mapping_fails_with_its_path(wiremock: WireMock) -> None:
    rejected = build_fixture_path("integration", "wiremock", "rejected_mapping.json")

    with pytest.raises(httpx.HTTPStatusError, match=r"wiremock/rejected_mapping\.json"):
        wiremock.load_stubs(rejected)


@pytest.mark.wiremock_stubs("secretsmanager/client_secret.json")
def test_wiremock_stubs_answer_when_the_test_starts(wiremock: WireMock) -> None:
    client = create_secrets_manager_client(wiremock.endpoint)

    secret = client.get_secret_value(SecretId=_CLIENT_SECRET_ARN)

    assert secret["SecretString"] == "secret-1"


def test_wiremock_reset_removes_every_mapping(wiremock: WireMock) -> None:
    wiremock.load_stubs(build_fixture_path("integration", "wiremock", "secretsmanager", "client_secret.json"))

    wiremock.reset()

    assert httpx.get(f"{wiremock.endpoint}/__admin/mappings").json()["mappings"] == []


@pytest.mark.usefixtures("wiremock")
def test_a_second_wiremock_refuses_to_start_on_the_taken_port() -> None:
    with pytest.raises(RuntimeError, match=rf"^port {WIREMOCK_HOST_PORT} is taken: WireMock needs it"):
        WireMock().start()


def test_moto_server_reset_forgets_every_key(kms: MotoServer) -> None:
    key_arn = kms.create_key()

    kms.reset()

    with pytest.raises(ClientError, match=r"NotFoundException"):
        create_kms_client(kms.endpoint).describe_key(KeyId=key_arn)
