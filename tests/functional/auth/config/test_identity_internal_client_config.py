from collections.abc import Iterator

import boto3
import pytest
from moto import mock_aws
from mypy_boto3_dynamodb.service_resource import Table

from bff_subscriptions.auth.adapter.inbound.internal.identity_internal_client import CreateIdentityRequest, IdentityResponse
from bff_subscriptions.auth.adapter.outbound.dynamodb.dynamodb_identity_client import to_person_id
from bff_subscriptions.auth.config.app_config import MissingConfigError
from bff_subscriptions.auth.config.identity_internal_client_config import build_identity_internal_client

pytestmark = pytest.mark.functional

_USER_POOL_ID = "eu-west-1_test"


@pytest.fixture
def identities(monkeypatch: pytest.MonkeyPatch) -> Iterator[Table]:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "eu-west-1")
    with mock_aws():
        table = boto3.resource("dynamodb").create_table(
            TableName="identities",
            KeySchema=[{"AttributeName": "providerSubject", "KeyType": "HASH"}],
            AttributeDefinitions=[{"AttributeName": "providerSubject", "AttributeType": "S"}],
            BillingMode="PAY_PER_REQUEST",
        )
        table.put_item(Item={"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana", "identityId": "identity-ana", "personId": "person-ana"})
        monkeypatch.setenv("IDENTITIES_TABLE_ARN", table.table_arn)
        monkeypatch.setenv("COGNITO_USER_POOL_ID", _USER_POOL_ID)
        yield table


@pytest.mark.usefixtures("identities")
def test_client_built_from_the_environment_finds_identities_in_the_identities_table() -> None:
    client = build_identity_internal_client()

    assert client.find_by_subject("sub-ana") == IdentityResponse(identity_id="identity-ana", person_id="person-ana", email=None)


def test_client_built_from_the_environment_creates_identities_in_the_identities_table(identities: Table) -> None:
    client = build_identity_internal_client()

    created = client.create(CreateIdentityRequest(subject="sub-new", username="new", email="new@example.com", email_verified=False))

    item = identities.get_item(Key={"providerSubject": f"cognito#{_USER_POOL_ID}#sub-new"})["Item"]
    assert (created.identity_id, created.person_id) == (item["identityId"], to_person_id(created.identity_id))


@pytest.mark.usefixtures("identities")
def test_client_needs_the_identities_table(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IDENTITIES_TABLE_ARN")

    with pytest.raises(MissingConfigError, match=r"^environment variable IDENTITIES_TABLE_ARN is not set$"):
        build_identity_internal_client()
