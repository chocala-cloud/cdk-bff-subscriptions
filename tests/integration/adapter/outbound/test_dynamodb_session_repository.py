import uuid
from dataclasses import replace
from datetime import timedelta

import pytest
from aws_cdk import Environment
from aws_cdk.assertions import Template
from botocore.exceptions import ClientError
from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource, Table

from bff_subscriptions.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
from bff_subscriptions.domain.model.session import Session
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, create_config
from tests.support.stubs import NOW, create_session

pytestmark = pytest.mark.integration

_SESSION_1_HASH = "84097828fc31a8c8d29210df48901a85de7fd013f686b17be77d1be29cb7a98b"


def _create_sessions_table(dynamodb: DynamoDBServiceResource) -> Table:
    # The key schema comes from the synthesized template, so the test follows the deployed table
    stack = BffSubscriptionsDataStack(
        create_app(), "BffSubscriptionsData-development", environment_config=create_config(), env=Environment(account=TEST_ACCOUNT)
    )
    (table,) = Template.from_stack(stack).find_resources("AWS::DynamoDB::GlobalTable").values()
    return dynamodb.create_table(
        TableName=f"sessions-{uuid.uuid4()}",
        KeySchema=table["Properties"]["KeySchema"],
        AttributeDefinitions=table["Properties"]["AttributeDefinitions"],
        BillingMode="PAY_PER_REQUEST",
    )


@pytest.fixture
def repository(dynamodb: DynamoDBServiceResource) -> DynamoDbSessionRepository:
    return DynamoDbSessionRepository(table=_create_sessions_table(dynamodb), new_session_id=lambda: "session-1", clock=lambda: NOW)


def _new_session(person_id: str | None = None) -> Session:
    return replace(create_session(identity_id="identity-1", person_id=person_id), session_id=None, created_at=None, updated_at=None)


@pytest.mark.parametrize("person_id", [None, "person-1"], ids=["without-person", "with-person"])
def test_created_session_reads_back_with_its_id_and_timestamps(repository: DynamoDbSessionRepository, person_id: str | None) -> None:
    session = _new_session(person_id=person_id)

    session_id = repository.create(session)

    assert repository.find(session_id) == replace(session, session_id="session-1", created_at=NOW, updated_at=NOW)


def test_new_session_ids_carry_256_random_bits(dynamodb: DynamoDBServiceResource) -> None:
    repository = DynamoDbSessionRepository(table=_create_sessions_table(dynamodb))

    first, second = repository.create(_new_session()), repository.create(_new_session())

    assert (len(first), first != second) == (43, True)


def test_session_is_stored_under_the_sha256_of_its_id_and_never_in_clear(repository: DynamoDbSessionRepository) -> None:
    repository.create(_new_session())

    item = repository.table.get_item(Key={"sessionId": _SESSION_1_HASH})["Item"]

    assert "session-1" not in item.values()


def test_session_item_expires_a_day_after_its_absolute_expiry(repository: DynamoDbSessionRepository) -> None:
    repository.create(_new_session())

    item = repository.table.get_item(Key={"sessionId": _SESSION_1_HASH})["Item"]

    assert item["ttl"] == int((NOW + timedelta(days=31)).timestamp())


def test_create_never_overwrites_an_existing_session(repository: DynamoDbSessionRepository) -> None:
    repository.create(_new_session())

    with pytest.raises(ClientError, match="ConditionalCheckFailedException"):
        repository.create(_new_session())


def test_deleted_session_is_gone(repository: DynamoDbSessionRepository) -> None:
    session_id = repository.create(_new_session())

    repository.delete(session_id)

    assert repository.find(session_id) is None
