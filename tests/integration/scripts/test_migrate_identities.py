import pytest
from mypy_boto3_dynamodb.service_resource import Table

from bff_subscriptions.auth.adapter.outbound.dynamodb.dynamodb_identity_client import DynamoDbIdentityClient
from bff_subscriptions.auth.domain.model.identity import Identity
from scripts.migrate_identities import MigratedIdentity, Outcome, PersonIdSource, migrate_identities

pytestmark = pytest.mark.integration

_USER_POOL_ID = "eu-west-1_test"
_ANA = "01JD8X3Q5M7G2V9K4T6R8W0Y1Z"
_ANA_PERSON = "01JD8X3Q5MEMXSH19EWRKPH0Q2"
_LEO = "01KAB2C3D4E5F6G7H8J9K0M1N2"
_LEO_PERSON = "01KAB2C3D4BJSWVF2XN63Z44G7"
_ANA_KEY = {"providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana"}


@pytest.mark.dynamodb_items("modulith_identities", "ana_linked.json")
def test_linked_identity_is_copied_with_its_ids_and_only_the_attributes_auth_owns(modulith_identities_table: Table, identities_table: Table) -> None:
    migrated = migrate_identities(modulith_identities_table, identities_table, apply=True)

    assert migrated == (MigratedIdentity(identity_id=_ANA, outcome=Outcome.COPIED, person_id_source=PersonIdSource.STORED),)
    assert identities_table.get_item(Key=_ANA_KEY)["Item"] == {
        "providerSubject": f"cognito#{_USER_POOL_ID}#sub-ana",
        "identityId": _ANA,
        "personId": _ANA_PERSON,
        "username": "ana",
        "status": "active",
        "createdAt": "2026-11-01T09:00:00.000Z",
    }


@pytest.mark.dynamodb_items("modulith_identities", "leo_not_linked.json")
def test_identity_without_a_person_yet_gets_the_derived_person_id(modulith_identities_table: Table, identities_table: Table) -> None:
    migrated = migrate_identities(modulith_identities_table, identities_table, apply=True)

    assert migrated == (MigratedIdentity(identity_id=_LEO, outcome=Outcome.COPIED, person_id_source=PersonIdSource.DERIVED),)
    assert identities_table.get_item(Key={"providerSubject": f"cognito#{_USER_POOL_ID}#sub-leo"})["Item"]["personId"] == _LEO_PERSON


@pytest.mark.dynamodb_items("modulith_identities", "ana_with_another_person.json")
def test_person_id_that_is_not_the_derived_one_is_kept_and_reported(modulith_identities_table: Table, identities_table: Table) -> None:
    migrated = migrate_identities(modulith_identities_table, identities_table, apply=True)

    assert migrated == (MigratedIdentity(identity_id=_ANA, outcome=Outcome.COPIED, person_id_source=PersonIdSource.MISMATCHED),)
    assert identities_table.get_item(Key=_ANA_KEY)["Item"]["personId"] == _LEO_PERSON


@pytest.mark.dynamodb_items("modulith_identities", "ana_linked.json", "leo_not_linked.json")
def test_dry_run_reports_the_copies_and_writes_nothing(modulith_identities_table: Table, identities_table: Table) -> None:
    migrated = migrate_identities(modulith_identities_table, identities_table, apply=False)

    assert {(identity.identity_id, identity.outcome) for identity in migrated} == {(_ANA, Outcome.WOULD_COPY), (_LEO, Outcome.WOULD_COPY)}
    assert identities_table.scan()["Count"] == 0


@pytest.mark.dynamodb_items("modulith_identities", "ana_linked.json")
def test_second_run_finds_every_identity_already_migrated(modulith_identities_table: Table, identities_table: Table) -> None:
    migrate_identities(modulith_identities_table, identities_table, apply=True)

    migrated = migrate_identities(modulith_identities_table, identities_table, apply=True)

    assert [identity.outcome for identity in migrated] == [Outcome.ALREADY_MIGRATED]
    assert identities_table.scan()["Count"] == 1


@pytest.mark.dynamodb_items("modulith_identities", "ana_linked.json")
@pytest.mark.dynamodb_items("identities", "sub_ana_with_another_identity.json")
def test_subject_that_got_another_identity_before_the_migration_is_a_conflict_and_keeps_it(
    modulith_identities_table: Table, identities_table: Table
) -> None:
    migrated = migrate_identities(modulith_identities_table, identities_table, apply=True)

    assert [identity.outcome for identity in migrated] == [Outcome.CONFLICT]
    assert identities_table.get_item(Key=_ANA_KEY)["Item"]["identityId"] == _LEO


@pytest.mark.dynamodb_items("modulith_identities", "ana_linked.json")
def test_migrated_identity_signs_in_with_the_auth_module(modulith_identities_table: Table, identities_table: Table) -> None:
    migrate_identities(modulith_identities_table, identities_table, apply=True)
    identity_client = DynamoDbIdentityClient(identities=identities_table, user_pool_id=_USER_POOL_ID)

    found = (
        identity_client.find_by_subject("sub-ana"),
        identity_client.find_by_identity_id(_ANA),
        identity_client.create("sub-ana", "ana", "ana@example.com", True),
    )

    assert found == (Identity(_ANA, "sub-ana", _ANA_PERSON, None, None),) * 3
