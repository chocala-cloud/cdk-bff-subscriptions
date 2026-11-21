import uuid
from typing import Any

import pytest
from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource, Table

from bff_subscriptions.auth.adapter.outbound.dynamodb.dynamodb_identity_client import DynamoDbIdentityClient
from bff_subscriptions.auth.domain.model.identity import Identity
from scripts.migrate_identities import MigratedIdentity, Outcome, PersonIdSource, migrate_identities
from tests.support.tables import create_table_from_data_stack

pytestmark = pytest.mark.integration

_USER_POOL_ID = "eu-west-1_test"
_ANA = "01JD8X3Q5M7G2V9K4T6R8W0Y1Z"
_ANA_PERSON = "01JD8X3Q5MEMXSH19EWRKPH0Q2"
_LEO = "01KAB2C3D4E5F6G7H8J9K0M1N2"
_LEO_PERSON = "01KAB2C3D4BJSWVF2XN63Z44G7"
_ANA_KEY = {"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana"}


@pytest.fixture
def modulith_identities(dynamodb: DynamoDBServiceResource) -> Table:
    # Mirrors the identities table of cdk-modulith-core: personId is absent until the person is linked
    return dynamodb.create_table(
        TableName=f"modulith-identities-{uuid.uuid4()}",
        KeySchema=[{"AttributeName": "providerSubject", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "providerSubject", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )


@pytest.fixture
def identities(dynamodb: DynamoDBServiceResource) -> Table:
    return create_table_from_data_stack(dynamodb, "IdentitiesTable")


def _create_modulith_item(subject: str, identity_id: str, *, person_id: str | None = None) -> dict[str, Any]:
    item = {
        "providerSubject": f"cognito#{_USER_POOL_ID}#{subject}",
        "identityId": identity_id,
        "userId": subject,
        "username": subject.removeprefix("sub-"),
        "status": "active",
        "createdAt": "2026-11-01T09:00:00.000Z",
        "updatedAt": "2026-11-02T09:00:00.000Z",
    }
    return item if person_id is None else item | {"personId": person_id}


def test_linked_identity_is_copied_with_its_ids_and_only_the_attributes_auth_owns(modulith_identities: Table, identities: Table) -> None:
    modulith_identities.put_item(Item=_create_modulith_item("sub-ana", _ANA, person_id=_ANA_PERSON))

    migrated = migrate_identities(modulith_identities, identities, apply=True)

    assert migrated == (MigratedIdentity(identity_id=_ANA, outcome=Outcome.COPIED, person_id_source=PersonIdSource.STORED),)
    assert identities.get_item(Key=_ANA_KEY)["Item"] == {
        "providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana",
        "identityId": _ANA,
        "personId": _ANA_PERSON,
        "username": "ana",
        "status": "active",
        "createdAt": "2026-11-01T09:00:00.000Z",
    }


def test_identity_without_a_person_yet_gets_the_derived_person_id(modulith_identities: Table, identities: Table) -> None:
    modulith_identities.put_item(Item=_create_modulith_item("sub-leo", _LEO))

    migrated = migrate_identities(modulith_identities, identities, apply=True)

    assert migrated == (MigratedIdentity(identity_id=_LEO, outcome=Outcome.COPIED, person_id_source=PersonIdSource.DERIVED),)
    assert identities.get_item(Key={"providerSubject": f"cognito#{_USER_POOL_ID}#sub-leo"})["Item"]["personId"] == _LEO_PERSON


def test_person_id_that_is_not_the_derived_one_is_kept_and_reported(modulith_identities: Table, identities: Table) -> None:
    modulith_identities.put_item(Item=_create_modulith_item("sub-ana", _ANA, person_id=_LEO_PERSON))

    migrated = migrate_identities(modulith_identities, identities, apply=True)

    assert migrated == (MigratedIdentity(identity_id=_ANA, outcome=Outcome.COPIED, person_id_source=PersonIdSource.MISMATCHED),)
    assert identities.get_item(Key=_ANA_KEY)["Item"]["personId"] == _LEO_PERSON


def test_dry_run_reports_the_copies_and_writes_nothing(modulith_identities: Table, identities: Table) -> None:
    modulith_identities.put_item(Item=_create_modulith_item("sub-ana", _ANA, person_id=_ANA_PERSON))
    modulith_identities.put_item(Item=_create_modulith_item("sub-leo", _LEO))

    migrated = migrate_identities(modulith_identities, identities, apply=False)

    assert {(identity.identity_id, identity.outcome) for identity in migrated} == {(_ANA, Outcome.WOULD_COPY), (_LEO, Outcome.WOULD_COPY)}
    assert identities.scan()["Count"] == 0


def test_second_run_finds_every_identity_already_migrated(modulith_identities: Table, identities: Table) -> None:
    modulith_identities.put_item(Item=_create_modulith_item("sub-ana", _ANA, person_id=_ANA_PERSON))
    migrate_identities(modulith_identities, identities, apply=True)

    migrated = migrate_identities(modulith_identities, identities, apply=True)

    assert [identity.outcome for identity in migrated] == [Outcome.ALREADY_MIGRATED]
    assert identities.scan()["Count"] == 1


def test_subject_that_got_another_identity_before_the_migration_is_a_conflict_and_keeps_it(modulith_identities: Table, identities: Table) -> None:
    modulith_identities.put_item(Item=_create_modulith_item("sub-ana", _ANA, person_id=_ANA_PERSON))
    DynamoDbIdentityClient(identities=identities, user_pool_id=_USER_POOL_ID, new_identity_id=lambda: _LEO).create(
        "sub-ana", "ana", "ana@example.com", True
    )

    migrated = migrate_identities(modulith_identities, identities, apply=True)

    assert [identity.outcome for identity in migrated] == [Outcome.CONFLICT]
    assert identities.get_item(Key=_ANA_KEY)["Item"]["identityId"] == _LEO


def test_migrated_identity_signs_in_with_the_auth_module(modulith_identities: Table, identities: Table) -> None:
    modulith_identities.put_item(Item=_create_modulith_item("sub-ana", _ANA, person_id=_ANA_PERSON))
    migrate_identities(modulith_identities, identities, apply=True)
    identity_client = DynamoDbIdentityClient(identities=identities, user_pool_id=_USER_POOL_ID)

    found = (
        identity_client.find_by_subject("sub-ana"),
        identity_client.find_by_identity_id(_ANA),
        identity_client.create("sub-ana", "ana", "ana@example.com", True),
    )

    assert found == (Identity(_ANA, "sub-ana", _ANA_PERSON, None, None),) * 3
