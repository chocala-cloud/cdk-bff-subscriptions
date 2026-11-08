from collections.abc import Mapping
from typing import Any

import pytest
from aws_cdk import Environment
from aws_cdk.assertions import Template

from infra.config.environment import EnvironmentConfig, EnvironmentName
from infra.stacks.github_access_stack import GithubAccessStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, create_config

pytestmark = pytest.mark.infra

_ISSUER = "token.actions.githubusercontent.com"


def _synth(config: EnvironmentConfig) -> Template:
    stack = GithubAccessStack(
        create_app(),
        f"GithubAccessBffSubscriptions-{config.env_slug}",
        environment_config=config,
        env=Environment(account=TEST_ACCOUNT, region=config.region),
    )
    return Template.from_stack(stack)


def _role(template: Template) -> Mapping[str, Any]:
    roles = template.find_resources("AWS::IAM::Role")
    assert len(roles) == 1, "expected exactly one role"
    properties: Mapping[str, Any] = next(iter(roles.values()))["Properties"]
    return properties


@pytest.fixture
def dev() -> Template:
    return _synth(create_config())


def test_stack_owns_one_role_and_nothing_else(dev: Template) -> None:
    dev.resource_count_is("AWS::IAM::Role", 1)
    dev.resource_count_is("AWS::IAM::Policy", 0)


def test_provider_is_referenced_not_created(dev: Template) -> None:
    dev.resource_count_is("AWS::IAM::OIDCProvider", 0)


@pytest.mark.parametrize(("env", "env_slug"), [("DEVELOPMENT", "development"), ("PRODUCTION", "production")], ids=["development", "production"])
def test_trust_is_exactly_this_repository_and_environment(env: EnvironmentName, env_slug: str) -> None:
    template = _synth(create_config(env=env))

    assert _role(template)["AssumeRolePolicyDocument"]["Statement"] == [
        {
            "Action": "sts:AssumeRoleWithWebIdentity",
            "Condition": {
                "StringEquals": {
                    f"{_ISSUER}:aud": "sts.amazonaws.com",
                    f"{_ISSUER}:sub": f"repo:avila-labs-dev/cdk-bff-subscriptions:environment:{env_slug}",
                }
            },
            "Effect": "Allow",
            "Principal": {"Federated": f"arn:aws:iam::{TEST_ACCOUNT}:oidc-provider/{_ISSUER}"},
        }
    ]


def test_role_may_only_assume_the_cdk_bootstrap_roles(dev: Template) -> None:
    role = _role(dev)

    assert role["Policies"] == [
        {
            "PolicyName": "AssumeCdkBootstrapRoles",
            "PolicyDocument": {
                "Statement": [{"Action": "sts:AssumeRole", "Effect": "Allow", "Resource": f"arn:aws:iam::{TEST_ACCOUNT}:role/cdk-hnb659fds-*"}],
                "Version": "2012-10-17",
            },
        }
    ]
    assert "ManagedPolicyArns" not in role


def test_role_name_and_session_length(dev: Template) -> None:
    dev.has_resource_properties("AWS::IAM::Role", {"RoleName": "github-deploy-cdk-bff-subscriptions", "MaxSessionDuration": 3600})


def test_role_is_tagged(dev: Template) -> None:
    assert _role(dev)["Tags"] == [
        {"Key": "Environment", "Value": "DEVELOPMENT"},
        {"Key": "ManagedBy", "Value": "cdk"},
        {"Key": "Project", "Value": "cdk-bff-subscriptions"},
    ]


def test_role_arn_is_the_only_output_and_has_no_export(dev: Template) -> None:
    outputs = dev.find_outputs("*")
    assert outputs, "no output in the template: the export check would be vacuous"

    assert outputs == {"DeployRoleArn": {"Value": {"Fn::GetAtt": ["DeployRole885297C3", "Arn"]}}}


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {"DeployRole885297C3"}
