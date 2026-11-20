from collections.abc import Iterator

import boto3
import pytest
from moto import mock_aws

from bff_subscriptions.auth.adapter.inbound.internal.identity_internal_client import (
    CreateIdentityRequest,
    IdentityInternalClientError,
    IdentityResponse,
)
from bff_subscriptions.auth.config.app_config import MissingConfigError
from bff_subscriptions.auth.config.identity_internal_client_config import build_identity_internal_client

pytestmark = pytest.mark.functional

_USER_POOL_ID = "eu-west-1_test"


@pytest.fixture
def identities(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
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
        yield


@pytest.mark.usefixtures("identities")
def test_client_built_from_the_environment_finds_identities_in_the_identities_table() -> None:
    client = build_identity_internal_client(can_create=False)

    assert client.find_by_subject("sub-ana") == IdentityResponse(identity_id="identity-ana", person_id="person-ana")


@pytest.mark.usefixtures("identities")
def test_client_that_cannot_create_refuses_to_create() -> None:
    client = build_identity_internal_client(can_create=False)

    with pytest.raises(IdentityInternalClientError, match=r"^identity client was built without the create identity function$"):
        client.create(CreateIdentityRequest(subject="sub-new", username="new"))


@pytest.mark.usefixtures("identities")
def test_client_that_can_create_needs_the_create_identity_function() -> None:
    with pytest.raises(MissingConfigError, match=r"^environment variable CREATE_IDENTITY_FUNCTION_ARN is not set$"):
        build_identity_internal_client(can_create=True)
