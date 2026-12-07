import re
from typing import Any

import pytest
from aws_cdk import Environment
from aws_cdk.assertions import Match, Template

from infra.config.environment import EnvironmentConfig, EnvironmentName
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, TEST_EXTRA_CALLBACK_URL, TEST_EXTRA_LOGOUT_URL, create_config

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
    assert tables, "no table in the template: the replica assertions would be vacuous"
    return [replica for table in tables.values() for replica in table["Properties"]["Replicas"]]


def _table(template: Template, logical_id: str) -> dict[str, Any]:
    properties: dict[str, Any] = template.to_json()["Resources"][logical_id]["Properties"]
    return properties


def _ssm_parameter(template: Template, path: str) -> str:
    names: list[str] = [name for name, parameter in template.to_json()["Parameters"].items() if parameter["Default"] == path]
    assert len(names) == 1, f"the stack does not read {path} exactly once"
    return names[0]


def _collect_colors(node: Any) -> list[str]:
    if not isinstance(node, dict):
        return []
    colors: list[str] = []
    for key, value in node.items():
        if key.lower().endswith("color"):
            colors.append(value)
        colors.extend(_collect_colors(value))
    return colors


@pytest.fixture
def dev() -> Template:
    return _synth(create_config())


def test_owns_two_tables_one_key_and_its_alias(dev: Template) -> None:
    dev.resource_count_is("AWS::DynamoDB::GlobalTable", 2)
    dev.resource_count_is("AWS::KMS::Key", 1)
    dev.resource_count_is("AWS::KMS::Alias", 1)


def test_sessions_table_is_keyed_by_session_id_only(dev: Template) -> None:
    sessions = _table(dev, "SessionsTable7C302024")

    assert (sessions["KeySchema"], sessions["AttributeDefinitions"]) == (
        [{"AttributeName": "sessionId", "KeyType": "HASH"}],
        [{"AttributeName": "sessionId", "AttributeType": "S"}],
    )


def test_sessions_table_has_no_secondary_index(dev: Template) -> None:
    assert "GlobalSecondaryIndexes" not in _table(dev, "SessionsTable7C302024")


def test_sessions_expire_through_ttl(dev: Template) -> None:
    assert _table(dev, "SessionsTable7C302024")["TimeToLiveSpecification"] == {"AttributeName": "ttl", "Enabled": True}


def test_identities_table_is_keyed_by_the_provider_subject(dev: Template) -> None:
    identities = _table(dev, "IdentitiesTableCD62DAD4")

    assert (identities["KeySchema"], identities["AttributeDefinitions"]) == (
        [{"AttributeName": "providerSubject", "KeyType": "HASH"}],
        [{"AttributeName": "providerSubject", "AttributeType": "S"}, {"AttributeName": "identityId", "AttributeType": "S"}],
    )


def test_identities_are_found_by_identity_id_with_every_attribute(dev: Template) -> None:
    assert _table(dev, "IdentitiesTableCD62DAD4")["GlobalSecondaryIndexes"] == [
        {
            "IndexName": "byIdentityId",
            "KeySchema": [{"AttributeName": "identityId", "KeyType": "HASH"}],
            "Projection": {"ProjectionType": "ALL"},
        }
    ]


def test_identities_never_expire(dev: Template) -> None:
    assert "TimeToLiveSpecification" not in _table(dev, "IdentitiesTableCD62DAD4")


def test_identities_can_be_restored_to_any_point_in_time(dev: Template) -> None:
    replicas = _table(dev, "IdentitiesTableCD62DAD4")["Replicas"]

    assert [replica["PointInTimeRecoverySpecification"] for replica in replicas] == [{"PointInTimeRecoveryEnabled": True}]


@pytest.mark.parametrize("logical_id", ["SessionsTable7C302024", "IdentitiesTableCD62DAD4"], ids=["sessions", "identities"])
def test_table_is_billed_on_demand(dev: Template, logical_id: str) -> None:
    assert _table(dev, logical_id)["BillingMode"] == "PAY_PER_REQUEST"


def test_every_replica_is_protected_from_deletion(dev: Template) -> None:
    assert [replica["DeletionProtectionEnabled"] for replica in _replicas(dev)] == [True, True]


@pytest.mark.parametrize("resource_type", ["AWS::DynamoDB::GlobalTable", "AWS::KMS::Key", "AWS::Cognito::UserPoolClient"])
def test_stateful_resources_are_retained(dev: Template, resource_type: str) -> None:
    resources = dev.find_resources(resource_type)
    assert resources, f"no {resource_type} in the template: the retention check would be vacuous"

    policies = {(res["DeletionPolicy"], res["UpdateReplacePolicy"]) for res in resources.values()}

    assert policies == {("Retain", "Retain")}


def test_session_key_rotates(dev: Template) -> None:
    dev.has_resource_properties("AWS::KMS::Key", {"EnableKeyRotation": True})


def test_session_key_only_encrypts_refresh_tokens(dev: Template) -> None:
    dev.has_resource_properties("AWS::KMS::Key", {"Description": "Encrypts refresh tokens in sessions"})


def test_session_key_alias_uses_the_env_slug(dev: Template) -> None:
    dev.has_resource_properties("AWS::KMS::Alias", {"AliasName": "alias/avila-labs/development/cdk-bff-subscriptions/session-key"})


def test_owns_one_web_client(dev: Template) -> None:
    dev.resource_count_is("AWS::Cognito::UserPoolClient", 1)
    dev.resource_count_is("Custom::DescribeCognitoUserPoolClient", 1)


def test_owns_the_client_secret_and_the_login_state_secret(dev: Template) -> None:
    dev.resource_count_is("AWS::SecretsManager::Secret", 2)


def test_web_client_is_confidential_and_allows_only_the_code_flow(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {
            "GenerateSecret": True,
            "ExplicitAuthFlows": ["ALLOW_REFRESH_TOKEN_AUTH"],
            "AllowedOAuthFlows": ["code"],
            "AllowedOAuthFlowsUserPoolClient": True,
            "AllowedOAuthScopes": ["openid", "email"],
            "SupportedIdentityProviders": ["COGNITO"],
            "PreventUserExistenceErrors": "ENABLED",
            "EnableTokenRevocation": True,
        },
    )


def test_web_client_tokens_last_an_hour_and_its_refresh_token_thirty_days(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {
            "AccessTokenValidity": 60,
            "IdTokenValidity": 60,
            "RefreshTokenValidity": 43200,
            "TokenValidityUnits": {"AccessToken": "minutes", "IdToken": "minutes", "RefreshToken": "minutes"},
        },
    )


def test_web_client_belongs_to_the_platform_user_pool(dev: Template) -> None:
    user_pool_id = _ssm_parameter(dev, "/avila-labs/development/cdk-platform-infra/cognito/user-pool-id")

    dev.has_resource_properties("AWS::Cognito::UserPoolClient", {"UserPoolId": {"Ref": user_pool_id}})


@pytest.mark.parametrize(
    ("env", "zone_name_path"),
    [
        ("DEVELOPMENT", "/avila-labs/development/cdk-platform-infra/dns/zone-name"),
        ("PRODUCTION", "/avila-labs/production/cdk-platform-infra/dns/zone-name"),
    ],
    ids=["development", "production"],
)
def test_web_client_returns_to_the_app_callback_and_logs_out_to_the_landing(env: EnvironmentName, zone_name_path: str) -> None:
    template = _synth(create_config(env=env))
    zone_name = _ssm_parameter(template, zone_name_path)

    template.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {
            "CallbackURLs": [{"Fn::Join": ["", ["https://app.", {"Ref": zone_name}, "/api/auth/callback"]]}],
            "LogoutURLs": [{"Fn::Join": ["", ["https://", {"Ref": zone_name}]]}],
        },
    )


def test_web_client_also_returns_to_the_extra_callbacks_and_logs_out_to_the_extra_logout_urls() -> None:
    template = _synth(
        create_config(
            extra_callback_urls=(TEST_EXTRA_CALLBACK_URL, "https://preview.test/api/auth/callback"), extra_logout_urls=(TEST_EXTRA_LOGOUT_URL,)
        )
    )
    zone_name = _ssm_parameter(template, "/avila-labs/development/cdk-platform-infra/dns/zone-name")

    template.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {
            "CallbackURLs": [
                {"Fn::Join": ["", ["https://app.", {"Ref": zone_name}, "/api/auth/callback"]]},
                "https://localhost:3001/api/auth/callback",
                "https://preview.test/api/auth/callback",
            ],
            "LogoutURLs": [{"Fn::Join": ["", ["https://", {"Ref": zone_name}]]}, "http://localhost:3000"],
        },
    )


def test_web_client_has_one_managed_login_style(dev: Template) -> None:
    dev.resource_count_is("AWS::Cognito::ManagedLoginBranding", 1)


def test_managed_login_style_belongs_to_the_web_client(dev: Template) -> None:
    user_pool_id = _ssm_parameter(dev, "/avila-labs/development/cdk-platform-infra/cognito/user-pool-id")

    dev.has_resource_properties(
        "AWS::Cognito::ManagedLoginBranding",
        {"UserPoolId": {"Ref": user_pool_id}, "ClientId": {"Ref": "BffSubscriptionsUserPoolClientE0AE49AD"}},
    )


def test_managed_login_uses_the_landing_palette(dev: Template) -> None:
    # has_resource_properties matches nested objects partially, so the rest of Settings is ignored
    dev.has_resource_properties(
        "AWS::Cognito::ManagedLoginBranding",
        {
            "Settings": {
                "components": {
                    "pageBackground": {"lightMode": {"color": "fffbe6ff"}},
                    "primaryButton": {"lightMode": {"defaults": {"backgroundColor": "2e5fa8ff", "textColor": "ffffffff"}}},
                    "pageText": {"lightMode": {"headingColor": "0e1c32ff"}},
                },
                "componentClasses": {"link": {"lightMode": {"defaults": {"textColor": "264e8aff"}}}},
            }
        },
    )


def test_managed_login_is_light_only(dev: Template) -> None:
    dev.has_resource_properties("AWS::Cognito::ManagedLoginBranding", {"Settings": {"categories": {"global": {"colorSchemeMode": "LIGHT"}}}})


def test_managed_login_form_shows_no_logo(dev: Template) -> None:
    dev.has_resource_properties("AWS::Cognito::ManagedLoginBranding", {"Settings": {"components": {"form": {"logo": {"enabled": False}}}}})


def test_managed_login_colors_are_rgba_hex(dev: Template) -> None:
    styles = dev.find_resources("AWS::Cognito::ManagedLoginBranding")
    assert styles, "no managed login style in the template: the color check would be vacuous"
    colors: list[str] = []
    for style in styles.values():
        colors.extend(_collect_colors(style["Properties"]["Settings"]))
    assert colors, "no colors in the managed login settings: the format check would be vacuous"

    malformed = [color for color in colors if not re.fullmatch(r"[0-9a-f]{8}", color)]

    assert malformed == []


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        (
            "DEVELOPMENT",
            {
                "/avila-labs/development/cdk-platform-infra/cognito/user-pool-id",
                "/avila-labs/development/cdk-platform-infra/dns/zone-name",
            },
        ),
        (
            "PRODUCTION",
            {
                "/avila-labs/production/cdk-platform-infra/cognito/user-pool-id",
                "/avila-labs/production/cdk-platform-infra/dns/zone-name",
            },
        ),
    ],
    ids=["development", "production"],
)
def test_each_environment_reads_only_its_own_parameters(env: EnvironmentName, expected: set[str]) -> None:
    template = _synth(create_config(env=env))

    paths = {parameter["Default"] for parameter in template.to_json()["Parameters"].values() if parameter["Default"].startswith("/avila-labs/")}

    assert paths == expected


def test_client_secret_lives_in_secrets_manager_and_is_never_a_literal(dev: Template) -> None:
    dev.has_resource(
        "AWS::SecretsManager::Secret",
        {
            "Properties": Match.object_like(
                {
                    "Name": "avila-labs/development/cdk-bff-subscriptions/cognito/client-secret",
                    "SecretString": {
                        "Fn::GetAtt": ["BffSubscriptionsUserPoolClientDescribeCognitoUserPoolClientB3DC277F", "UserPoolClient.ClientSecret"]
                    },
                }
            ),
            "DeletionPolicy": "Delete",
        },
    )


def test_login_state_secret_is_generated_by_secrets_manager_and_never_a_literal(dev: Template) -> None:
    dev.has_resource(
        "AWS::SecretsManager::Secret",
        {
            "Properties": Match.object_like(
                {
                    "Name": "avila-labs/development/cdk-bff-subscriptions/login-state-secret",
                    "Description": "Seals the BFF login cookie",
                    "GenerateSecretString": {"PasswordLength": 64, "ExcludePunctuation": True},
                    "SecretString": Match.absent(),
                }
            ),
            "DeletionPolicy": "Delete",
        },
    )


def test_the_secret_reader_can_only_describe_clients_of_this_pool(dev: Template) -> None:
    policies = dev.find_resources("AWS::IAM::Policy")
    assert policies, "no IAM policy in the template: the permission check would be vacuous"
    user_pool_id = _ssm_parameter(dev, "/avila-labs/development/cdk-platform-infra/cognito/user-pool-id")

    statements = [statement for policy in policies.values() for statement in policy["Properties"]["PolicyDocument"]["Statement"]]

    assert statements == [
        {
            "Action": "cognito-idp:DescribeUserPoolClient",
            "Effect": "Allow",
            "Resource": {"Fn::Join": ["", ["arn:aws:cognito-idp:eu-west-1:111111111111:userpool/", {"Ref": user_pool_id}]]},
        }
    ]


def test_resources_are_tagged(dev: Template) -> None:
    dev.has_resource_properties("AWS::KMS::Key", {"Tags": _TAGS})
    dev.has_resource_properties("AWS::SecretsManager::Secret", {"Tags": _TAGS})
    assert [replica["Tags"] for replica in _replicas(dev)] == [_TAGS, _TAGS]


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {
        "AWS679f53fac002430cb0da5b7982bd22872D164C4C",
        "AWS679f53fac002430cb0da5b7982bd2287LogGroup449FB7C2",
        "AWS679f53fac002430cb0da5b7982bd2287ServiceRoleC1EA0FF2",
        "BffSubscriptionsCognitoClientSecret95646593",
        "BffSubscriptionsManagedLoginBranding",
        "BffSubscriptionsUserPoolClientDescribeCognitoUserPoolClientB3DC277F",
        "BffSubscriptionsUserPoolClientDescribeCognitoUserPoolClientCustomResourcePolicy90E6A5A9",
        "BffSubscriptionsUserPoolClientE0AE49AD",
        "IdentitiesTableCD62DAD4",
        "LoginStateSecretBE3E3CC6",
        "SessionKey0FE01E29",
        "SessionKeyAliasE94A08C0",
        "SessionsTable7C302024",
    }
