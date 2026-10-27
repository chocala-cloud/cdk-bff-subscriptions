import importlib
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from aws_cdk import Environment
from aws_cdk.assertions import Match, Template

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from infra.stacks.bff_subscriptions_stack import BffSubscriptionsStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, create_config

pytestmark = pytest.mark.infra

_TAG_LIST = [
    {"Key": "Environment", "Value": "DEVELOPMENT"},
    {"Key": "ManagedBy", "Value": "cdk"},
    {"Key": "Project", "Value": "cdk-bff-subscriptions"},
]
_TAG_MAP = {"Environment": "DEVELOPMENT", "ManagedBy": "cdk", "Project": "cdk-bff-subscriptions"}
_SESSION_KEY_ARN = {
    "Fn::GetStackOutput": {
        "StackName": "BffSubscriptionsData-development",
        "Region": "eu-west-1",
        "OutputName": "PublishOutputFnGetAttSessionKey0FE01E29Arn7B6273FF",
    }
}
_SESSIONS_TABLE_NAME = {
    "Fn::GetStackOutput": {
        "StackName": "BffSubscriptionsData-development",
        "Region": "eu-west-1",
        "OutputName": "PublishOutputRefSessionsTable7C3020240F8C8DEA",
    }
}
_COGNITO_CLIENT_ID = {
    "Fn::GetStackOutput": {
        "StackName": "BffSubscriptionsData-development",
        "Region": "eu-west-1",
        "OutputName": "PublishOutputRefBffSubscriptionsUserPoolClientE0AE49ADD5B47D3F",
    }
}


def _synth(config: EnvironmentConfig, code_path: Path) -> Template:
    app = create_app()
    env = Environment(account=TEST_ACCOUNT, region=config.region)
    data = BffSubscriptionsDataStack(app, f"BffSubscriptionsData-{config.env_slug}", environment_config=config, env=env)
    stack = BffSubscriptionsStack(
        app,
        f"BffSubscriptions-{config.env_slug}",
        environment_config=config,
        env=env,
        code_path=code_path,
        session_storage=data.session_storage,
        web_client=data.web_client,
    )
    return Template.from_stack(stack)


def _function(template: Template, function_name: str) -> Mapping[str, Any]:
    functions = template.find_resources("AWS::Lambda::Function", {"Properties": {"FunctionName": function_name}})
    assert len(functions) == 1, f"expected exactly one function named {function_name}"
    return next(iter(functions.values()))


def _parameters(template: Template) -> dict[str, Any]:
    return {resource["Properties"]["Name"]: resource["Properties"]["Value"] for resource in template.find_resources("AWS::SSM::Parameter").values()}


@pytest.fixture
def dev(tmp_path: Path) -> Template:
    return _synth(create_config(), tmp_path)


@pytest.fixture
def prod(tmp_path: Path) -> Template:
    return _synth(create_config(env="PRODUCTION"), tmp_path)


def test_owns_the_api_its_url_and_the_login(dev: Template) -> None:
    dev.resource_count_is("AWS::ApiGatewayV2::Api", 1)
    dev.resource_count_is("AWS::ApiGatewayV2::Stage", 1)
    dev.resource_count_is("AWS::ApiGatewayV2::Route", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Integration", 0)
    dev.resource_count_is("AWS::Lambda::Permission", 0)
    dev.resource_count_is("AWS::SSM::Parameter", 1)
    dev.resource_count_is("AWS::Lambda::Function", 1)
    dev.resource_count_is("AWS::IAM::Role", 1)
    dev.resource_count_is("AWS::IAM::Policy", 1)
    dev.resource_count_is("AWS::Logs::LogGroup", 1)


def test_http_api_is_an_http_api_without_cors(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::ApiGatewayV2::Api",
        {"Name": "bff-subscriptions-development", "ProtocolType": "HTTP", "CorsConfiguration": Match.absent()},
    )


def test_http_api_auto_deploys_its_default_stage(dev: Template) -> None:
    dev.has_resource_properties("AWS::ApiGatewayV2::Stage", {"StageName": "$default", "AutoDeploy": True})


def test_publishes_the_api_url_and_nothing_else(dev: Template) -> None:
    assert _parameters(dev) == {
        "/avila-labs/development/cdk-bff-subscriptions/api-url": {"Fn::GetAtt": ["HttpApiF5A9A8A7", "ApiEndpoint"]},
    }


def test_production_publishes_its_own_api_url(prod: Template) -> None:
    assert set(_parameters(prod)) == {"/avila-labs/production/cdk-bff-subscriptions/api-url"}


def test_login_function_runs_the_artifact_on_python_314_arm64(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "FunctionName": "bff-subscriptions-authentication-login-function-development",
            "Handler": "bff_subscriptions.lambdas.login_function.handler",
            "Runtime": "python3.14",
            "Architectures": ["arm64"],
            "MemorySize": 512,
            "Timeout": 10,
        },
    )


def test_login_function_logs_json_to_its_log_group(dev: Template) -> None:
    properties = _function(dev, "bff-subscriptions-authentication-login-function-development")["Properties"]

    assert properties["LoggingConfig"] == {"LogFormat": "JSON", "LogGroup": {"Ref": "AuthenticationLambdaLogGroup19222ECD"}}


def test_login_log_group_keeps_a_month_and_goes_with_the_stack(dev: Template) -> None:
    dev.has_resource(
        "AWS::Logs::LogGroup",
        {
            "Properties": Match.object_like(
                {"LogGroupName": "/avila-labs/development/bff-subscriptions-authentication-lambda-log-group", "RetentionInDays": 30}
            ),
            "DeletionPolicy": "Delete",
            "UpdateReplacePolicy": "Delete",
        },
    )


def test_login_function_gets_exactly_its_environment(dev: Template) -> None:
    properties = _function(dev, "bff-subscriptions-authentication-login-function-development")["Properties"]

    assert properties["Environment"]["Variables"] == {
        "ENV_SLUG": "development",
        "SESSIONS_TABLE_NAME": _SESSIONS_TABLE_NAME,
        "SESSION_KEY_ARN": _SESSION_KEY_ARN,
        "COGNITO_CLIENT_ID": _COGNITO_CLIENT_ID,
        "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
    }


def test_only_the_login_can_encrypt_with_the_session_key(dev: Template) -> None:
    policies = dev.find_resources("AWS::IAM::Policy")
    assert policies, "no IAM policy in the template: the permission check would be vacuous"

    statements = [statement for policy in policies.values() for statement in policy["Properties"]["PolicyDocument"]["Statement"]]

    assert statements == [{"Action": "kms:Encrypt", "Effect": "Allow", "Resource": _SESSION_KEY_ARN}]
    assert [policy["Properties"]["Roles"] for policy in policies.values()] == [[{"Ref": "AuthenticationLoginFunctionServiceRole94D9E728"}]]


def test_every_handler_resolves_to_a_function(dev: Template) -> None:
    handlers = [function["Properties"]["Handler"] for function in dev.find_resources("AWS::Lambda::Function").values()]
    assert handlers, "no function in the template: the handler check would be vacuous"

    for handler in handlers:
        module_name, _, function_name = handler.rpartition(".")
        assert callable(getattr(importlib.import_module(module_name), function_name)), handler


@pytest.mark.parametrize(
    ("resource_type", "tags"),
    [
        ("AWS::Lambda::Function", _TAG_LIST),
        ("AWS::IAM::Role", _TAG_LIST),
        ("AWS::Logs::LogGroup", _TAG_LIST),
        ("AWS::ApiGatewayV2::Api", _TAG_MAP),
        ("AWS::ApiGatewayV2::Stage", _TAG_MAP),
        ("AWS::SSM::Parameter", _TAG_MAP),
    ],
    ids=["function", "role", "log-group", "api", "stage", "parameter"],
)
def test_resources_are_tagged(dev: Template, resource_type: str, tags: object) -> None:
    resources = dev.find_resources(resource_type)
    assert resources, f"no {resource_type} in the template: the tag check would be vacuous"

    assert [resource["Properties"]["Tags"] for resource in resources.values()] == [tags] * len(resources)


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {
        "ApiUrlParameterF80EB5D4",
        "AuthenticationLambdaLogGroup19222ECD",
        "AuthenticationLoginFunction437FA7C5",
        "AuthenticationLoginFunctionServiceRole94D9E728",
        "AuthenticationLoginFunctionServiceRoleDefaultPolicy5E3D4A3F",
        "HttpApiDefaultStage3EEB07D6",
        "HttpApiF5A9A8A7",
    }
