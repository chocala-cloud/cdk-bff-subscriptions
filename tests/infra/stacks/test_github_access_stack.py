from collections.abc import Mapping
from typing import Any

import pytest
from aws_cdk import Environment
from aws_cdk.assertions import Template

from infra.config.environment import EnvironmentConfig
from infra.stacks.github_access_stack import GithubAccessStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, TEST_DEPLOY_ACTOR_ID, create_config, create_github

pytestmark = pytest.mark.infra

_SUBJECT_PREFIX = "repo:chocala-cloud@328672814/cdk-bff-subscriptions@1423753169"
_PROVIDER_ARN = f"arn:aws:iam::{TEST_ACCOUNT}:oidc-provider/token.actions.githubusercontent.com"
_AUD = "token.actions.githubusercontent.com:aud"
_SUB = "token.actions.githubusercontent.com:sub"
_ACTOR_ID = "token.actions.githubusercontent.com:actor_id"
_DEPLOY_ROLE = "github-deploy-cdk-bff-subscriptions"
_DIFF_ROLE = "github-diff-cdk-bff-subscriptions"


def _synth(config: EnvironmentConfig) -> Template:
    stack = GithubAccessStack(
        create_app(),
        f"GithubAccessBffSubscriptions-{config.env_slug}",
        environment_config=config,
        env=Environment(account=TEST_ACCOUNT, region=config.region),
    )
    return Template.from_stack(stack)


def _role(template: Template, role_name: str) -> Mapping[str, Any]:
    roles = template.find_resources("AWS::IAM::Role", {"Properties": {"RoleName": role_name}})
    assert len(roles) == 1, f"expected exactly one role named {role_name}"
    properties: Mapping[str, Any] = next(iter(roles.values()))["Properties"]
    return properties


def _trust(template: Template, role_name: str) -> Mapping[str, Any]:
    statements = _role(template, role_name)["AssumeRolePolicyDocument"]["Statement"]
    assert len(statements) == 1, f"expected one trust statement on {role_name}"
    statement: Mapping[str, Any] = statements[0]
    return statement


def _policies(template: Template, role_name: str) -> dict[str, Any]:
    return {policy["PolicyName"]: policy["PolicyDocument"]["Statement"] for policy in _role(template, role_name)["Policies"]}


def _as_list(value: str | list[str]) -> list[str]:
    return value if isinstance(value, list) else [value]


@pytest.fixture
def dev() -> Template:
    return _synth(create_config())


@pytest.fixture
def prod() -> Template:
    return _synth(
        create_config(
            env="PRODUCTION",
            github=create_github(deploy_ref="refs/tags/v*", deploy_environment="production", deploy_actor_id=TEST_DEPLOY_ACTOR_ID),
        )
    )


@pytest.fixture
def prod_environment_only() -> Template:
    return _synth(
        create_config(
            env="PRODUCTION",
            github=create_github(deploy_ref=None, deploy_environment="production", deploy_actor_id=TEST_DEPLOY_ACTOR_ID),
        )
    )


def test_oidc_provider_is_imported_not_created(dev: Template) -> None:
    dev.resource_count_is("AWS::IAM::OIDCProvider", 0)
    dev.resource_count_is("Custom::AWSCDKOpenIdConnectProvider", 0)


def test_stack_owns_two_roles_and_nothing_else(dev: Template) -> None:
    dev.resource_count_is("AWS::IAM::Role", 2)
    dev.resource_count_is("AWS::IAM::Policy", 0)


def test_deploy_role_trusts_only_main_in_development(dev: Template) -> None:
    assert _trust(dev, _DEPLOY_ROLE) == {
        "Action": "sts:AssumeRoleWithWebIdentity",
        "Effect": "Allow",
        "Principal": {"Federated": _PROVIDER_ARN},
        "Condition": {
            "StringEquals": {_AUD: "sts.amazonaws.com"},
            "StringLike": {_SUB: f"{_SUBJECT_PREFIX}:ref:refs/heads/main"},
        },
    }


def test_deploy_role_in_production_trusts_the_owner_tags_and_the_production_environment(prod: Template) -> None:
    assert _trust(prod, _DEPLOY_ROLE)["Condition"] == {
        "StringEquals": {_AUD: "sts.amazonaws.com", _ACTOR_ID: "1234567"},
        "StringLike": {
            _SUB: [
                f"{_SUBJECT_PREFIX}:ref:refs/tags/v*",
                f"{_SUBJECT_PREFIX}:environment:production",
            ]
        },
    }


def test_deploy_role_without_a_ref_trusts_only_the_owner_runs_in_the_environment(prod_environment_only: Template) -> None:
    assert _trust(prod_environment_only, _DEPLOY_ROLE)["Condition"] == {
        "StringEquals": {_AUD: "sts.amazonaws.com", _ACTOR_ID: "1234567"},
        "StringLike": {_SUB: f"{_SUBJECT_PREFIX}:environment:production"},
    }


def test_deploy_role_may_only_assume_the_bootstrap_roles(dev: Template) -> None:
    assert _policies(dev, _DEPLOY_ROLE) == {
        "AssumeCdkBootstrapRoles": [
            {
                "Action": "sts:AssumeRole",
                "Effect": "Allow",
                "Resource": [
                    f"arn:aws:iam::{TEST_ACCOUNT}:role/cdk-hnb659fds-deploy-role-*",
                    f"arn:aws:iam::{TEST_ACCOUNT}:role/cdk-hnb659fds-file-publishing-role-*",
                    f"arn:aws:iam::{TEST_ACCOUNT}:role/cdk-hnb659fds-lookup-role-*",
                ],
            }
        ]
    }


def test_diff_role_trusts_pull_requests(dev: Template) -> None:
    assert _trust(dev, _DIFF_ROLE) == {
        "Action": "sts:AssumeRoleWithWebIdentity",
        "Effect": "Allow",
        "Principal": {"Federated": _PROVIDER_ARN},
        "Condition": {
            "StringEquals": {_AUD: "sts.amazonaws.com", _SUB: f"{_SUBJECT_PREFIX}:pull_request"},
        },
    }


def test_diff_role_only_reads_bff_stacks(dev: Template) -> None:
    assert _policies(dev, _DIFF_ROLE) == {
        "ReadBffStacks": [
            {
                "Action": ["cloudformation:DescribeStacks", "cloudformation:GetTemplate"],
                "Effect": "Allow",
                "Resource": f"arn:aws:cloudformation:*:{TEST_ACCOUNT}:stack/BffSubscriptions*-development/*",
            }
        ]
    }


def test_diff_role_reads_only_its_environment_stacks(prod: Template) -> None:
    statements = _policies(prod, _DIFF_ROLE)["ReadBffStacks"]

    assert [statement["Resource"] for statement in statements] == [f"arn:aws:cloudformation:*:{TEST_ACCOUNT}:stack/BffSubscriptions*-production/*"]


@pytest.mark.parametrize("role_name", [_DEPLOY_ROLE, _DIFF_ROLE])
def test_roles_hold_only_their_inline_policies(dev: Template, role_name: str) -> None:
    # A managed policy or a permissions boundary would add a key here
    assert set(_role(dev, role_name)) == {"AssumeRolePolicyDocument", "Policies", "RoleName", "Tags"}


def test_no_role_grants_every_action_or_resource(dev: Template) -> None:
    roles = dev.find_resources("AWS::IAM::Role")
    assert roles, "no role in the template: the assertion would be vacuous"

    statements: list[Mapping[str, Any]] = []
    for role in roles.values():
        for policy in role["Properties"]["Policies"]:
            statements.extend(policy["PolicyDocument"]["Statement"])
    assert statements, "roles found but no policy statements extracted"

    granted: list[str] = []
    for statement in statements:
        granted.extend(_as_list(statement["Action"]) + _as_list(statement["Resource"]))
    assert "*" not in granted


def test_stack_has_no_outputs(dev: Template) -> None:
    # The workflows write the role ARNs literally: nothing reads an output
    assert dev.find_outputs("*") == {}


def test_resources_are_tagged(dev: Template) -> None:
    roles = dev.find_resources("AWS::IAM::Role")
    assert len(roles) == 2, "expected the deploy and diff roles"

    for role in roles.values():
        assert role["Properties"]["Tags"] == [
            {"Key": "Environment", "Value": "DEVELOPMENT"},
            {"Key": "ManagedBy", "Value": "cdk"},
            {"Key": "Project", "Value": "cdk-bff-subscriptions"},
        ]


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {"DeployRole885297C3", "DiffRole1FF9755B"}
