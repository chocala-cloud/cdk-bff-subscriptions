import argparse
import sys
from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import TYPE_CHECKING, Any

import boto3

from bff_subscriptions.auth.adapter.outbound.dynamodb.dynamodb_identity_client import to_person_id
from infra.config.environments import environments

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


class Outcome(StrEnum):
    COPIED = "copied"
    WOULD_COPY = "would be copied"
    ALREADY_MIGRATED = "already migrated"
    CONFLICT = "conflict: the subject already has another identity"


class PersonIdSource(StrEnum):
    STORED = "stored"
    DERIVED = "derived"
    MISMATCHED = "stored, not the derived one"


@dataclass(frozen=True)
class MigratedIdentity:
    identity_id: str
    outcome: Outcome
    person_id_source: PersonIdSource


def migrate_identities(source: Table, target: Table, *, apply: bool) -> tuple[MigratedIdentity, ...]:
    migrated: list[MigratedIdentity] = []
    for item in _scan(source):
        migrated.append(_migrate(item, target, apply=apply))
    return tuple(migrated)


def _scan(table: Table) -> Iterator[Mapping[str, Any]]:
    response = table.scan(ConsistentRead=True)
    yield from response["Items"]
    while "LastEvaluatedKey" in response:
        response = table.scan(ConsistentRead=True, ExclusiveStartKey=response["LastEvaluatedKey"])
        yield from response["Items"]


def _migrate(item: Mapping[str, Any], target: Table, *, apply: bool) -> MigratedIdentity:
    identity_id = str(item["identityId"])
    person_id, person_id_source = _get_person_id(item, identity_id)
    row = {
        "providerSubject": str(item["providerSubject"]),
        "identityId": identity_id,
        "personId": person_id,
        "username": str(item["username"]),
        "status": str(item["status"]),
        "createdAt": str(item["createdAt"]),
    }
    return MigratedIdentity(identity_id=identity_id, outcome=_copy(row, target, apply=apply), person_id_source=person_id_source)


def _get_person_id(item: Mapping[str, Any], identity_id: str) -> tuple[str, PersonIdSource]:
    derived_person_id = to_person_id(identity_id)
    stored_person_id = item.get("personId")
    if stored_person_id is None:
        return derived_person_id, PersonIdSource.DERIVED
    if stored_person_id != derived_person_id:
        return str(stored_person_id), PersonIdSource.MISMATCHED
    return derived_person_id, PersonIdSource.STORED


def _copy(row: Mapping[str, str], target: Table, *, apply: bool) -> Outcome:
    existing = target.get_item(Key={"providerSubject": row["providerSubject"]}, ConsistentRead=True).get("Item")
    if existing is not None:
        return Outcome.ALREADY_MIGRATED if existing["identityId"] == row["identityId"] else Outcome.CONFLICT
    if not apply:
        return Outcome.WOULD_COPY
    try:
        target.put_item(Item=dict(row), ConditionExpression="attribute_not_exists(providerSubject)")
    except target.meta.client.exceptions.ConditionalCheckFailedException:
        return Outcome.CONFLICT
    return Outcome.COPIED


def _get_tables(session: boto3.Session, env_slug: str) -> tuple[Table, Table]:
    ssm = session.client("ssm")
    source_arn = ssm.get_parameter(Name=f"/avila-labs/{env_slug}/cdk-modulith-core/identity/identities-table-arn")["Parameter"]["Value"]
    stack_name = f"BffSubscriptionsData-{env_slug}"
    resources = session.client("cloudformation").describe_stack_resources(StackName=stack_name)["StackResources"]
    target_names = [resource["PhysicalResourceId"] for resource in resources if resource["LogicalResourceId"].startswith("IdentitiesTable")]
    if len(target_names) != 1:
        raise SystemExit(f"{stack_name} has no identities table yet: deploy it before migrating")
    dynamodb = session.resource("dynamodb")
    return dynamodb.Table(source_arn), dynamodb.Table(target_names[0])


def _print_report(migrated: tuple[MigratedIdentity, ...]) -> None:
    for identity in migrated:
        print(f"{identity.identity_id}: {identity.outcome}, personId {identity.person_id_source}")
    outcomes = Counter(identity.outcome for identity in migrated)
    print(", ".join(f"{count} {outcome}" for outcome, count in outcomes.items()) or "no identity to migrate")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Copy the identities of cdk-modulith-core into the BFF's identities table")
    parser.add_argument("--env", required=True, choices=[config.env_slug for config in environments.values()])
    parser.add_argument("--profile", required=True)
    parser.add_argument("--apply", action="store_true", help="write the copies; without it the run only reports them")
    arguments = parser.parse_args(argv)

    region = next(config.region for config in environments.values() if config.env_slug == arguments.env)
    source, target = _get_tables(boto3.Session(profile_name=arguments.profile, region_name=region), arguments.env)
    migrated = migrate_identities(source, target, apply=arguments.apply)
    _print_report(migrated)
    return 1 if any(identity.outcome is Outcome.CONFLICT for identity in migrated) else 0


if __name__ == "__main__":
    sys.exit(main())
