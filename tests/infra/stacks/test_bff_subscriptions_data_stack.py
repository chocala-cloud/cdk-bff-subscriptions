from typing import Any

import pytest
from aws_cdk import Environment
from aws_cdk.assertions import Match, Template

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, create_config

pytestmark = pytest.mark.infra

_TAGS = [
    {"Key": "Environment", "Value": "DEVELOPMENT"},
    {"Key": "ManagedBy", "Value": "cdk"},
    {"Key": "Project", "Value": "cdk-bff-subscriptions"},
]


def _synth(config: EnvironmentConfig) -> Template:
    stack = BffSubscriptionsDataStack(
        create_app(),
        f"BffSubscriptionsData-{config.env_slug}",
        environment_config=config,
        env=Environment(account=TEST_ACCOUNT, region=config.region),
    )
    return Template.from_stack(stack)


def _replicas(template: Template) -> list[dict[str, Any]]:
    tables = template.find_resources("AWS::DynamoDB::GlobalTable")
    assert tables, "no sessions table in the template: the replica assertions would be vacuous"
    return [replica for table in tables.values() for replica in table["Properties"]["Replicas"]]


@pytest.fixture
def dev() -> Template:
    return _synth(create_config())


def test_owns_one_table_one_key_and_its_alias(dev: Template) -> None:
    dev.resource_count_is("AWS::DynamoDB::GlobalTable", 1)
    dev.resource_count_is("AWS::KMS::Key", 1)
    dev.resource_count_is("AWS::KMS::Alias", 1)


def test_sessions_table_is_keyed_by_session_id_only(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::DynamoDB::GlobalTable",
        {
            "KeySchema": [{"AttributeName": "sessionId", "KeyType": "HASH"}],
            "AttributeDefinitions": [{"AttributeName": "sessionId", "AttributeType": "S"}],
        },
    )


def test_sessions_table_has_no_secondary_index(dev: Template) -> None:
    dev.has_resource_properties("AWS::DynamoDB::GlobalTable", {"GlobalSecondaryIndexes": Match.absent()})


def test_sessions_expire_through_ttl(dev: Template) -> None:
    dev.has_resource_properties("AWS::DynamoDB::GlobalTable", {"TimeToLiveSpecification": {"AttributeName": "ttl", "Enabled": True}})


def test_sessions_table_is_billed_on_demand(dev: Template) -> None:
    dev.has_resource_properties("AWS::DynamoDB::GlobalTable", {"BillingMode": "PAY_PER_REQUEST"})


def test_every_replica_is_protected_from_deletion(dev: Template) -> None:
    assert [replica["DeletionProtectionEnabled"] for replica in _replicas(dev)] == [True]


@pytest.mark.parametrize("resource_type", ["AWS::DynamoDB::GlobalTable", "AWS::KMS::Key"])
def test_stateful_resources_are_retained(dev: Template, resource_type: str) -> None:
    resources = dev.find_resources(resource_type)
    assert resources, f"no {resource_type} in the template: the retention check would be vacuous"

    policies = {(res["DeletionPolicy"], res["UpdateReplacePolicy"]) for res in resources.values()}

    assert policies == {("Retain", "Retain")}


def test_session_key_rotates(dev: Template) -> None:
    dev.has_resource_properties("AWS::KMS::Key", {"EnableKeyRotation": True})


def test_session_key_alias_uses_the_env_slug(dev: Template) -> None:
    dev.has_resource_properties("AWS::KMS::Alias", {"AliasName": "alias/avila-labs/development/cdk-bff-subscriptions/session-key"})


def test_resources_are_tagged(dev: Template) -> None:
    dev.has_resource_properties("AWS::KMS::Key", {"Tags": _TAGS})
    assert [replica["Tags"] for replica in _replicas(dev)] == [_TAGS]


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {
        "SessionKey0FE01E29",
        "SessionKeyAliasE94A08C0",
        "SessionsTable7C302024",
    }
