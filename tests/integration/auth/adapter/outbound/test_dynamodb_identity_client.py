import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial

import boto3
import pytest
from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource, Table
from ulid import ULID

from bff_subscriptions.auth.adapter.outbound.dynamodb.dynamodb_identity_client import DynamoDbIdentityClient
from bff_subscriptions.auth.domain.model.errors import InternalServerError
from bff_subscriptions.auth.domain.model.identity import Identity
from tests.support.tables import create_table_from_data_stack

pytestmark = pytest.mark.integration

_USER_POOL_ID = "eu-west-1_test"
_IDENTITY_ID = "01JD8X3Q5M7G2V9K4T6R8W0Y1Z"
_PERSON_ID = "01JD8X3Q5MEMXSH19EWRKPH0Q2"
_OTHER_IDENTITY_ID = "01KAB2C3D4E5F6G7H8J9K0M1N2"
_NOW = datetime(2026, 11, 20, 10, 30, tzinfo=UTC)


@pytest.fixture
def identities(dynamodb: DynamoDBServiceResource) -> Table:
    return create_table_from_data_stack(dynamodb, "IdentitiesTable")


@pytest.fixture
def identity_client(identities: Table) -> DynamoDbIdentityClient:
    return DynamoDbIdentityClient(identities=identities, user_pool_id=_USER_POOL_ID, new_identity_id=lambda: _IDENTITY_ID, clock=lambda: _NOW)


def test_created_identity_carries_the_person_id_derived_from_it(identity_client: DynamoDbIdentityClient) -> None:
    assert identity_client.create("sub-ana", "ana", "ana@example.com", True) == Identity(
        identity_id=_IDENTITY_ID, subject="sub-ana", person_id=_PERSON_ID, email="ana@example.com", email_verified=True
    )


def test_created_identity_is_stored_under_its_cognito_provider_subject(identity_client: DynamoDbIdentityClient, identities: Table) -> None:
    identity_client.create("sub-ana", "ana", "ana@example.com", True)

    item = identities.get_item(Key={"providerSubject": "cognito#eu-west-1_test#sub-ana"})["Item"]

    assert item == {
        "providerSubject": "cognito#eu-west-1_test#sub-ana",
        "identityId": _IDENTITY_ID,
        "personId": _PERSON_ID,
        "username": "ana",
        "email": "ana@example.com",
        "emailVerified": True,
        "status": "active",
        "createdAt": "2026-11-20T10:30:00.000Z",
    }


def test_created_identity_is_found_by_its_subject_and_by_its_id(identity_client: DynamoDbIdentityClient) -> None:
    created = identity_client.create("sub-ana", "ana", "ana@example.com", True)

    assert (identity_client.find_by_subject("sub-ana"), identity_client.find_by_identity_id(_IDENTITY_ID)) == (created, created)


def test_identity_stored_before_its_email_has_no_email(identity_client: DynamoDbIdentityClient, identities: Table) -> None:
    identities.put_item(Item={"providerSubject": "cognito#eu-west-1_test#sub-ana", "identityId": _IDENTITY_ID, "personId": _PERSON_ID})

    found = (identity_client.find_by_subject("sub-ana"), identity_client.find_by_identity_id(_IDENTITY_ID))

    expected = Identity(identity_id=_IDENTITY_ID, subject="sub-ana", person_id=_PERSON_ID, email=None, email_verified=None)
    assert found == (expected, expected)


def test_update_stores_the_email_and_leaves_the_rest_of_the_row(identity_client: DynamoDbIdentityClient, identities: Table) -> None:
    created = identity_client.create("sub-ana", "ana", "ana@example.com", True)

    identity_client.update(replace(created, email="ana@new.example", email_verified=False))

    item = identities.get_item(Key={"providerSubject": "cognito#eu-west-1_test#sub-ana"})["Item"]
    assert item == {
        "providerSubject": "cognito#eu-west-1_test#sub-ana",
        "identityId": _IDENTITY_ID,
        "personId": _PERSON_ID,
        "username": "ana",
        "email": "ana@new.example",
        "emailVerified": False,
        "status": "active",
        "createdAt": "2026-11-20T10:30:00.000Z",
    }


def test_updated_email_is_found_by_the_identity_id(identity_client: DynamoDbIdentityClient) -> None:
    updated = replace(identity_client.create("sub-ana", "ana", "ana@example.com", True), email="ana@new.example", email_verified=False)

    identity_client.update(updated)

    assert identity_client.find_by_identity_id(_IDENTITY_ID) == updated


def test_update_of_an_identity_not_stored_writes_no_row(identity_client: DynamoDbIdentityClient, identities: Table) -> None:
    missing = Identity(identity_id=_IDENTITY_ID, subject="sub-ana", person_id=_PERSON_ID, email="ana@example.com", email_verified=True)

    with pytest.raises(InternalServerError, match=rf"^identity '{_IDENTITY_ID}' is no longer stored under its subject$"):
        identity_client.update(missing)

    assert identities.scan()["Count"] == 0


def test_update_of_another_identity_under_the_same_subject_is_refused(identity_client: DynamoDbIdentityClient) -> None:
    created = identity_client.create("sub-ana", "ana", "ana@example.com", True)

    with pytest.raises(InternalServerError, match=rf"^identity '{_OTHER_IDENTITY_ID}' is no longer stored under its subject$"):
        identity_client.update(replace(created, identity_id=_OTHER_IDENTITY_ID, email="ana@new.example"))

    assert identity_client.find_by_subject("sub-ana") == created


def test_unknown_subject_and_unknown_identity_id_have_no_identity(identity_client: DynamoDbIdentityClient) -> None:
    identity_client.create("sub-ana", "ana", "ana@example.com", True)

    assert (identity_client.find_by_subject("sub-new"), identity_client.find_by_identity_id(_OTHER_IDENTITY_ID)) == (None, None)


def test_same_subject_of_another_user_pool_is_another_identity(identity_client: DynamoDbIdentityClient) -> None:
    identity_client.create("sub-ana", "ana", "ana@example.com", True)

    assert replace(identity_client, user_pool_id="eu-west-1_other").find_by_subject("sub-ana") is None


def test_creating_an_identity_that_exists_returns_the_existing_one(identity_client: DynamoDbIdentityClient, identities: Table) -> None:
    first = identity_client.create("sub-ana", "ana", "ana@example.com", True)

    again = replace(identity_client, new_identity_id=lambda: _OTHER_IDENTITY_ID).create("sub-ana", "ana", "ana@example.com", True)

    assert again == first
    assert identities.scan()["Count"] == 1


def test_two_concurrent_first_logins_create_one_identity(dynamodb: DynamoDBServiceResource, identities: Table) -> None:
    # arrange: each login runs in its own Lambda instance, with its own connection and its own new identity id
    clients = [_create_lambda_instance(dynamodb, identities.name, identity_id) for identity_id in (_IDENTITY_ID, _OTHER_IDENTITY_ID)]
    barrier = threading.Barrier(len(clients))

    # act
    with ThreadPoolExecutor(max_workers=len(clients)) as pool:
        first, second = pool.map(partial(_log_in_for_the_first_time, barrier=barrier), clients)

    # assert
    assert first == second
    assert identities.scan()["Count"] == 1


def test_new_identity_ids_are_distinct_ulids(identities: Table) -> None:
    identity_client = DynamoDbIdentityClient(identities=identities, user_pool_id=_USER_POOL_ID)

    ana, leo = identity_client.create("sub-ana", "ana", "ana@example.com", True), identity_client.create("sub-leo", "leo", "leo@example.com", False)

    assert [str(ULID.from_str(identity.identity_id)) for identity in (ana, leo)] == [ana.identity_id, leo.identity_id]
    assert ana.identity_id != leo.identity_id


def _create_lambda_instance(dynamodb: DynamoDBServiceResource, table_name: str, identity_id: str) -> DynamoDbIdentityClient:
    connection = boto3.resource(
        "dynamodb",
        region_name="eu-west-1",
        endpoint_url=dynamodb.meta.client.meta.endpoint_url,
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )
    return DynamoDbIdentityClient(identities=connection.Table(table_name), user_pool_id=_USER_POOL_ID, new_identity_id=lambda: identity_id)


def _log_in_for_the_first_time(identity_client: DynamoDbIdentityClient, barrier: threading.Barrier) -> Identity:
    barrier.wait()
    return identity_client.create("sub-ana", "ana", "ana@example.com", True)
