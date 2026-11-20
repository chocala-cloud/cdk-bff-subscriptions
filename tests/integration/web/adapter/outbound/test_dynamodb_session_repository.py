import uuid
from dataclasses import replace
from datetime import timedelta

import pytest
from aws_cdk import Environment
from aws_cdk.assertions import Template
from botocore.exceptions import ClientError
from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource, Table

from bff_subscriptions.web.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.session import Session
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, create_config
from tests.support.web.stubs import NOW, create_session

pytestmark = pytest.mark.integration

_SESSION_1_HASH = "84097828fc31a8c8d29210df48901a85de7fd013f686b17be77d1be29cb7a98b"
_LATER = NOW + timedelta(hours=2)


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


def _later(repository: DynamoDbSessionRepository) -> DynamoDbSessionRepository:
    return replace(repository, clock=lambda: _LATER)


def _stored(repository: DynamoDbSessionRepository) -> Session:
    session = repository.find(repository.create(_new_session()))
    assert session is not None, "the session was not stored"
    return session


def test_updated_session_reads_back_with_a_new_updated_at(repository: DynamoDbSessionRepository) -> None:
    read = _stored(repository)
    changed = replace(read, person_id="person-1", revalidated_at=_LATER, last_seen_at=_LATER)

    updated = _later(repository).update(changed)

    assert updated == replace(changed, updated_at=_LATER)
    assert repository.find("session-1") == updated


def test_update_keeps_the_creation_time_and_the_ttl(repository: DynamoDbSessionRepository) -> None:
    read = _stored(repository)

    _later(repository).update(replace(read, last_seen_at=_LATER))

    item = repository.table.get_item(Key={"sessionId": _SESSION_1_HASH})["Item"]
    assert (item["createdAt"], item["ttl"]) == ("2026-10-28T09:00:00.000Z", int((NOW + timedelta(days=31)).timestamp()))


def test_the_second_writer_of_the_same_read_loses_and_changes_nothing(repository: DynamoDbSessionRepository) -> None:
    read = _stored(repository)
    winner = _later(repository).update(replace(read, person_id="person-1"))

    with pytest.raises(InternalServerError, match=r"^the session changed after it was read$"):
        _later(repository).update(replace(read, last_seen_at=_LATER))

    assert repository.find("session-1") == winner


def test_update_never_resurrects_a_deleted_session(repository: DynamoDbSessionRepository) -> None:
    read = _stored(repository)
    repository.delete("session-1")

    with pytest.raises(InternalServerError, match=r"^the session changed after it was read$"):
        _later(repository).update(replace(read, last_seen_at=_LATER))

    assert repository.find("session-1") is None


def test_a_session_never_read_from_the_table_cannot_be_updated(repository: DynamoDbSessionRepository) -> None:
    with pytest.raises(ValueError, match=r"^only a session read from the table can be updated$"):
        repository.update(_new_session())
