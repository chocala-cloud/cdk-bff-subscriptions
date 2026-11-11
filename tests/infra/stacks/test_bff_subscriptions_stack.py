import importlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from aws_cdk.assertions import Match, Template

from infra.config.environment import EnvironmentConfig
from tests.support.factory.config import create_config
from tests.support.stacks import create_stacks

pytestmark = pytest.mark.infra

_TAG_LIST = [
    {"Key": "Environment", "Value": "DEVELOPMENT"},
    {"Key": "ManagedBy", "Value": "cdk"},
    {"Key": "Project", "Value": "cdk-bff-subscriptions"},
]
_TAG_MAP = {"Environment": "DEVELOPMENT", "ManagedBy": "cdk", "Project": "cdk-bff-subscriptions"}
_FUNCTIONS = ("login", "callback", "session", "refresh", "logout")
_XRAY = {"Action": ["xray:PutTelemetryRecords", "xray:PutTraceSegments"], "Effect": "Allow", "Resource": "*"}


def _data_output(output_name: str) -> dict[str, Any]:
    return {"Fn::GetStackOutput": {"StackName": "BffSubscriptionsData-development", "Region": "eu-west-1", "OutputName": output_name}}


_SESSION_KEY_ARN = _data_output("PublishOutputFnGetAttSessionKey0FE01E29Arn7B6273FF")
_LOGIN_STATE_SECRET_ARN = _data_output("PublishOutputRefLoginStateSecretBE3E3CC63045822E")
_SESSIONS_TABLE_NAME = _data_output("PublishOutputRefSessionsTable7C3020240F8C8DEA")
_SESSIONS_TABLE_ARN = _data_output("PublishOutputFnGetAttSessionsTable7C302024Arn5DD9B45F")
_COGNITO_CLIENT_ID = _data_output("PublishOutputRefBffSubscriptionsUserPoolClientE0AE49ADD5B47D3F")
_CLIENT_SECRET_ARN = _data_output("PublishOutputRefBffSubscriptionsCognitoClientSecret95646593681221CE")


def _synth(config: EnvironmentConfig, code_path: Path) -> Template:
    return Template.from_stack(create_stacks(config, code_path).bff)


def _function(template: Template, name: str, area: str = "authentication") -> Mapping[str, Any]:
    function_name = f"bff-subscriptions-{area}-{name}-function-development"
    functions = template.find_resources("AWS::Lambda::Function", {"Properties": {"FunctionName": function_name}})
    assert len(functions) == 1, f"expected exactly one function named {function_name}"
    return next(iter(functions.values()))


def _statements(template: Template, name: str, area: str = "authentication") -> list[dict[str, Any]]:
    role = _function(template, name, area)["Properties"]["Role"]["Fn::GetAtt"][0]
    policies = [policy for policy in template.find_resources("AWS::IAM::Policy").values() if policy["Properties"]["Roles"] == [{"Ref": role}]]
    assert len(policies) == 1, f"expected exactly one policy on the role of {name}"
    statements: list[dict[str, Any]] = policies[0]["Properties"]["PolicyDocument"]["Statement"]
    return statements


def _allow(action: str | list[str], resource: Mapping[str, Any] | list[Mapping[str, Any]]) -> dict[str, Any]:
    return {"Action": action, "Effect": "Allow", "Resource": resource}


def _parameters(template: Template) -> dict[str, Any]:
    return {resource["Properties"]["Name"]: resource["Properties"]["Value"] for resource in template.find_resources("AWS::SSM::Parameter").values()}


def _ssm(template: Template, path: str) -> dict[str, str]:
    names = [name for name, parameter in template.to_json()["Parameters"].items() if parameter["Default"] == path]
    assert len(names) == 1, f"the stack does not read {path} exactly once"
    return {"Ref": names[0]}


@pytest.fixture
def dev(tmp_path: Path) -> Template:
    return _synth(create_config(), tmp_path)


@pytest.fixture
def prod(tmp_path: Path) -> Template:
    return _synth(create_config(env="PRODUCTION"), tmp_path)


def test_owns_the_api_its_url_its_authorizer_six_functions_and_their_alarms_but_no_route_or_stage(dev: Template) -> None:
    dev.resource_count_is("AWS::ApiGatewayV2::Api", 1)
    dev.resource_count_is("AWS::ApiGatewayV2::Stage", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Authorizer", 1)
    dev.resource_count_is("AWS::ApiGatewayV2::Route", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Integration", 0)
    dev.resource_count_is("AWS::Lambda::Permission", 1)
    dev.resource_count_is("AWS::SSM::Parameter", 1)
    dev.resource_count_is("AWS::Lambda::Function", 6)
    dev.resource_count_is("AWS::IAM::Role", 6)
    dev.resource_count_is("AWS::IAM::Policy", 6)
    dev.resource_count_is("AWS::Logs::LogGroup", 2)
    dev.resource_count_is("AWS::SNS::Topic", 1)
    dev.resource_count_is("AWS::CloudWatch::Alarm", 3)


def test_http_api_is_an_http_api_without_cors(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::ApiGatewayV2::Api",
        {"Name": "bff-subscriptions-development", "ProtocolType": "HTTP", "CorsConfiguration": Match.absent()},
    )


def test_publishes_the_api_url_and_nothing_else(dev: Template) -> None:
    assert _parameters(dev) == {
        "/avila-labs/development/cdk-bff-subscriptions/api-url": {"Fn::GetAtt": ["HttpApiF5A9A8A7", "ApiEndpoint"]},
    }


def test_production_publishes_its_own_api_url(prod: Template) -> None:
    assert set(_parameters(prod)) == {"/avila-labs/production/cdk-bff-subscriptions/api-url"}


def test_session_authorizer_is_a_simple_lambda_authorizer_cached_per_cookie_and_route(dev: Template) -> None:
    (authorizer,) = dev.find_resources("AWS::ApiGatewayV2::Authorizer").values()

    assert authorizer["Properties"] == {
        "ApiId": {"Ref": "HttpApiF5A9A8A7"},
        "Name": "session",
        "AuthorizerType": "REQUEST",
        "AuthorizerPayloadFormatVersion": "2.0",
        "AuthorizerUri": {
            "Fn::Join": [
                "",
                [
                    "arn:aws:apigateway:eu-west-1:lambda:path/2015-03-31/functions/",
                    {"Fn::GetAtt": ["AuthorizationSessionFunction2E99C15E", "Arn"]},
                    "/invocations",
                ],
            ]
        },
        "IdentitySource": ["$request.header.cookie", "$context.routeKey"],
        "EnableSimpleResponses": True,
        "AuthorizerResultTtlInSeconds": 300,
    }


def test_only_the_session_authorizer_of_this_api_can_invoke_the_authorizer_function(dev: Template) -> None:
    function = {"Fn::GetAtt": ["AuthorizationSessionFunction2E99C15E", "Arn"]}
    permissions = [permission["Properties"] for permission in dev.find_resources("AWS::Lambda::Permission").values()]

    invokers = [permission for permission in permissions if permission["FunctionName"] == function]

    assert invokers == [
        {
            "Action": "lambda:InvokeFunction",
            "FunctionName": function,
            "Principal": "apigateway.amazonaws.com",
            "SourceArn": {
                "Fn::Join": [
                    "",
                    [
                        "arn:aws:execute-api:eu-west-1:111111111111:",
                        {"Ref": "HttpApiF5A9A8A7"},
                        "/authorizers/",
                        {"Ref": "SessionAuthorizer15127555"},
                    ],
                ]
            },
        }
    ]


@pytest.mark.parametrize("name", _FUNCTIONS)
def test_function_runs_the_artifact_on_python_314_arm64(dev: Template, name: str) -> None:
    properties = _function(dev, name)["Properties"]

    assert (properties["Handler"], properties["Runtime"], properties["Architectures"]) == (
        f"bff_subscriptions.lambdas.{name}_function.handler",
        "python3.14",
        ["arm64"],
    )
    assert (properties["MemorySize"], properties["Timeout"]) == (1024, 10)
    assert properties["LoggingConfig"] == {"LogFormat": "JSON", "LogGroup": {"Ref": "AuthenticationLambdaLogGroup19222ECD"}}


def test_authorizer_function_runs_the_artifact_on_python_314_arm64_within_the_api_gateway_limit(dev: Template) -> None:
    properties = _function(dev, "session", "authorization")["Properties"]

    assert (properties["Handler"], properties["Runtime"], properties["Architectures"]) == (
        "bff_subscriptions.lambdas.session_authorizer_function.handler",
        "python3.14",
        ["arm64"],
    )
    assert (properties["MemorySize"], properties["Timeout"]) == (1024, 10)
    assert properties["LoggingConfig"] == {"LogFormat": "JSON", "LogGroup": {"Ref": "AuthorizationLambdaLogGroupA5EAC65C"}}


@pytest.mark.parametrize("area", ["authentication", "authorization"])
def test_lambda_log_group_keeps_a_month_and_goes_with_the_stack(dev: Template, area: str) -> None:
    dev.has_resource(
        "AWS::Logs::LogGroup",
        {
            "Properties": Match.object_like(
                {"LogGroupName": f"/avila-labs/development/bff-subscriptions-{area}-lambda-log-group", "RetentionInDays": 30}
            ),
            "DeletionPolicy": "Delete",
            "UpdateReplacePolicy": "Delete",
        },
    )


def test_each_function_gets_exactly_its_environment(dev: Template) -> None:
    domain = _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/domain")
    issuer = _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/issuer-url")
    user_pool_id = _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/user-pool-id")
    landing_url = _ssm(dev, "/avila-labs/development/web-subscriptions/chocala-web-landing-development/url")
    app_url = _ssm(dev, "/avila-labs/development/web-subscriptions/chocala-web-subscriptions-development/url")
    identities_arn = _ssm(dev, "/avila-labs/development/cdk-modulith-core/identity/identities-table-arn")
    create_identity_arn = _ssm(dev, "/avila-labs/development/cdk-modulith-core/identity/create-identity-function-arn")
    redirect_uri = {"Fn::Join": ["", [app_url, "/api/auth/callback"]]}
    service = {"POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication"}

    environments = {name: _function(dev, name)["Properties"]["Environment"]["Variables"] for name in _FUNCTIONS}

    assert environments == {
        "login": {
            "LOGIN_STATE_SECRET_ARN": _LOGIN_STATE_SECRET_ARN,
            "COGNITO_DOMAIN": domain,
            "COGNITO_CLIENT_ID": _COGNITO_CLIENT_ID,
            "COGNITO_REDIRECT_URI": redirect_uri,
            "COGNITO_LOGOUT_URI": landing_url,
        }
        | service,
        "callback": {
            "SESSIONS_TABLE_NAME": _SESSIONS_TABLE_NAME,
            "LOGIN_STATE_SECRET_ARN": _LOGIN_STATE_SECRET_ARN,
            "SESSION_KEY_ARN": _SESSION_KEY_ARN,
            "COGNITO_DOMAIN": domain,
            "COGNITO_ISSUER_URL": issuer,
            "COGNITO_USER_POOL_ID": user_pool_id,
            "COGNITO_CLIENT_ID": _COGNITO_CLIENT_ID,
            "COGNITO_CLIENT_SECRET_ARN": _CLIENT_SECRET_ARN,
            "COGNITO_REDIRECT_URI": redirect_uri,
            "IDENTITIES_TABLE_ARN": identities_arn,
            "CREATE_IDENTITY_FUNCTION_ARN": create_identity_arn,
        }
        | service,
        "session": {"SESSIONS_TABLE_NAME": _SESSIONS_TABLE_NAME} | service,
        "refresh": {
            "SESSIONS_TABLE_NAME": _SESSIONS_TABLE_NAME,
            "SESSION_KEY_ARN": _SESSION_KEY_ARN,
            "COGNITO_DOMAIN": domain,
            "COGNITO_USER_POOL_ID": user_pool_id,
            "COGNITO_CLIENT_ID": _COGNITO_CLIENT_ID,
            "COGNITO_CLIENT_SECRET_ARN": _CLIENT_SECRET_ARN,
            "COGNITO_REDIRECT_URI": redirect_uri,
            "IDENTITIES_TABLE_ARN": identities_arn,
        }
        | service,
        "logout": {
            "SESSIONS_TABLE_NAME": _SESSIONS_TABLE_NAME,
            "COGNITO_DOMAIN": domain,
            "COGNITO_CLIENT_ID": _COGNITO_CLIENT_ID,
            "COGNITO_REDIRECT_URI": redirect_uri,
            "COGNITO_LOGOUT_URI": landing_url,
        }
        | service,
    }


def test_authorizer_function_gets_exactly_its_environment(dev: Template) -> None:
    app_url = _ssm(dev, "/avila-labs/development/web-subscriptions/chocala-web-subscriptions-development/url")

    environment = _function(dev, "session", "authorization")["Properties"]["Environment"]["Variables"]

    assert environment == {
        "SESSIONS_TABLE_NAME": _SESSIONS_TABLE_NAME,
        "SESSION_KEY_ARN": _SESSION_KEY_ARN,
        "COGNITO_DOMAIN": _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/domain"),
        "COGNITO_USER_POOL_ID": _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/user-pool-id"),
        "COGNITO_CLIENT_ID": _COGNITO_CLIENT_ID,
        "COGNITO_CLIENT_SECRET_ARN": _CLIENT_SECRET_ARN,
        "COGNITO_REDIRECT_URI": {"Fn::Join": ["", [app_url, "/api/auth/callback"]]},
        "IDENTITIES_TABLE_ARN": _ssm(dev, "/avila-labs/development/cdk-modulith-core/identity/identities-table-arn"),
        "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authorization",
    }


def test_authorizer_function_can_revalidate_and_rewrite_sessions_and_nothing_else(dev: Template) -> None:
    identities_arn = _ssm(dev, "/avila-labs/development/cdk-modulith-core/identity/identities-table-arn")

    assert _statements(dev, "session", "authorization") == [
        _XRAY,
        _allow("kms:Decrypt", _SESSION_KEY_ARN),
        _allow(["dynamodb:DeleteItem", "dynamodb:GetItem", "dynamodb:PutItem"], _SESSIONS_TABLE_ARN),
        _allow(["secretsmanager:DescribeSecret", "secretsmanager:GetSecretValue"], _CLIENT_SECRET_ARN),
        _allow("dynamodb:Query", {"Fn::Join": ["", [identities_arn, "/index/byIdentityId"]]}),
    ]


def test_each_function_can_do_exactly_its_use_case_on_its_own_resources(dev: Template) -> None:
    identities_arn = _ssm(dev, "/avila-labs/development/cdk-modulith-core/identity/identities-table-arn")
    create_identity_arn = _ssm(dev, "/avila-labs/development/cdk-modulith-core/identity/create-identity-function-arn")

    statements = {name: _statements(dev, name) for name in _FUNCTIONS}

    assert statements == {
        "login": [_XRAY, _allow(["secretsmanager:DescribeSecret", "secretsmanager:GetSecretValue"], _LOGIN_STATE_SECRET_ARN)],
        "callback": [
            _XRAY,
            _allow(["secretsmanager:DescribeSecret", "secretsmanager:GetSecretValue"], [_CLIENT_SECRET_ARN, _LOGIN_STATE_SECRET_ARN]),
            _allow("kms:Encrypt", _SESSION_KEY_ARN),
            _allow("dynamodb:PutItem", _SESSIONS_TABLE_ARN),
            _allow("dynamodb:GetItem", identities_arn),
            _allow("lambda:InvokeFunction", create_identity_arn),
        ],
        "session": [_XRAY, _allow("dynamodb:GetItem", _SESSIONS_TABLE_ARN)],
        "refresh": [
            _XRAY,
            _allow(["kms:Decrypt", "kms:Encrypt"], _SESSION_KEY_ARN),
            _allow(["dynamodb:DeleteItem", "dynamodb:GetItem", "dynamodb:PutItem"], _SESSIONS_TABLE_ARN),
            _allow(["secretsmanager:DescribeSecret", "secretsmanager:GetSecretValue"], _CLIENT_SECRET_ARN),
            _allow("dynamodb:Query", {"Fn::Join": ["", [identities_arn, "/index/byIdentityId"]]}),
        ],
        "logout": [_XRAY, _allow("dynamodb:DeleteItem", _SESSIONS_TABLE_ARN)],
    }


def test_no_statement_grants_a_wildcard(dev: Template) -> None:
    statements = [statement for name in _FUNCTIONS for statement in _statements(dev, name)] + _statements(dev, "session", "authorization")
    assert statements, "no statement found: the wildcard check would be vacuous"

    wildcards = [statement for statement in statements if "*" in json.dumps(statement["Action"]) or "*" in json.dumps(statement["Resource"])]

    # X-Ray has no resource-level permissions: its two actions are the only wildcard allowed, once per function
    assert wildcards == [_XRAY] * 6


def test_every_function_is_traced(dev: Template) -> None:
    functions = dev.find_resources("AWS::Lambda::Function")
    assert functions, "no function in the template: the tracing check would be vacuous"

    assert [function["Properties"]["TracingConfig"] for function in functions.values()] == [{"Mode": "Active"}] * len(functions)


def test_alarms_notify_the_alarm_topic(dev: Template) -> None:
    alarms = dev.find_resources("AWS::CloudWatch::Alarm")
    assert alarms, "no alarm in the template: the action check would be vacuous"

    dev.has_resource_properties("AWS::SNS::Topic", {"TopicName": "bff-subscriptions-alarms-development"})
    assert [alarm["Properties"]["AlarmActions"] for alarm in alarms.values()] == [[{"Ref": "AlarmTopicD01E77F9"}]] * 3


def test_api_5xx_alarm_fires_on_the_first_server_error(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::CloudWatch::Alarm",
        {
            "AlarmName": "bff-subscriptions-api-5xx-development",
            "Namespace": "AWS/ApiGateway",
            "MetricName": "5xx",
            "Dimensions": [{"Name": "ApiId", "Value": {"Ref": "HttpApiF5A9A8A7"}}],
            "Statistic": "Sum",
            "Period": 300,
            "Threshold": 1,
            "EvaluationPeriods": 1,
            "ComparisonOperator": "GreaterThanOrEqualToThreshold",
            "TreatMissingData": "notBreaching",
        },
    )


def _summed_functions(template: Template, alarm_name: str, metric_name: str) -> list[str]:
    alarms = template.find_resources("AWS::CloudWatch::Alarm", {"Properties": {"AlarmName": alarm_name}})
    assert len(alarms) == 1, f"expected exactly one alarm named {alarm_name}"
    alarm = next(iter(alarms.values()))["Properties"]
    expression, *metrics = alarm["Metrics"]

    assert (expression["Expression"], expression["Label"]) == ("SUM(METRICS())", f"{metric_name} of every function")
    assert (alarm["Threshold"], alarm["EvaluationPeriods"], alarm["ComparisonOperator"], alarm["TreatMissingData"]) == (
        1,
        1,
        "GreaterThanOrEqualToThreshold",
        "notBreaching",
    )
    assert {(metric["MetricStat"]["Metric"]["MetricName"], metric["MetricStat"]["Stat"], metric["MetricStat"]["Period"]) for metric in metrics} == {
        (metric_name, "Sum", 300)
    }
    return sorted(metric["MetricStat"]["Metric"]["Dimensions"][0]["Value"]["Ref"] for metric in metrics)


@pytest.mark.parametrize(("alarm_name", "metric_name"), [("lambda-errors", "Errors"), ("lambda-throttles", "Throttles")])
def test_lambda_alarm_sums_every_function_of_the_stack_within_the_cloudwatch_limit(dev: Template, alarm_name: str, metric_name: str) -> None:
    functions = sorted(dev.find_resources("AWS::Lambda::Function"))

    summed = _summed_functions(dev, f"bff-subscriptions-{alarm_name}-development", metric_name)

    assert summed == functions
    # CloudWatch accepts at most 10 metrics in an alarm's math expression
    assert len(summed) <= 10


def test_production_alarms_sum_its_own_functions(prod: Template) -> None:
    functions = sorted(prod.find_resources("AWS::Lambda::Function"))

    assert _summed_functions(prod, "bff-subscriptions-lambda-errors-production", "Errors") == functions


def test_every_handler_resolves_to_a_function(dev: Template) -> None:
    handlers = [function["Properties"]["Handler"] for function in dev.find_resources("AWS::Lambda::Function").values()]
    assert handlers, "no function in the template: the handler check would be vacuous"

    for handler in handlers:
        module_name, _, function_name = handler.rpartition(".")
        assert callable(getattr(importlib.import_module(module_name), function_name)), handler


def test_production_reads_only_production_parameters(prod: Template) -> None:
    paths = {parameter["Default"] for parameter in prod.to_json()["Parameters"].values() if parameter["Default"].startswith("/avila-labs/")}

    assert paths == {
        "/avila-labs/production/cdk-platform-infra/cognito/domain",
        "/avila-labs/production/cdk-platform-infra/cognito/issuer-url",
        "/avila-labs/production/cdk-platform-infra/cognito/user-pool-id",
        "/avila-labs/production/web-subscriptions/chocala-web-subscriptions-production/url",
        "/avila-labs/production/web-subscriptions/chocala-web-landing-production/url",
        "/avila-labs/production/cdk-modulith-core/identity/identities-table-arn",
        "/avila-labs/production/cdk-modulith-core/identity/create-identity-function-arn",
    }


@pytest.mark.parametrize(
    ("resource_type", "tags"),
    [
        ("AWS::Lambda::Function", _TAG_LIST),
        ("AWS::IAM::Role", _TAG_LIST),
        ("AWS::Logs::LogGroup", _TAG_LIST),
        ("AWS::SNS::Topic", _TAG_LIST),
        ("AWS::CloudWatch::Alarm", _TAG_LIST),
        ("AWS::ApiGatewayV2::Api", _TAG_MAP),
        ("AWS::SSM::Parameter", _TAG_MAP),
    ],
    ids=["function", "role", "log-group", "topic", "alarm", "api", "parameter"],
)
def test_resources_are_tagged(dev: Template, resource_type: str, tags: object) -> None:
    resources = dev.find_resources(resource_type)
    assert resources, f"no {resource_type} in the template: the tag check would be vacuous"

    assert [resource["Properties"]["Tags"] for resource in resources.values()] == [tags] * len(resources)


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {
        "AlarmTopicD01E77F9",
        "ApiServerErrorAlarm0098B6E3",
        "ApiUrlParameterF80EB5D4",
        "AuthenticationCallbackFunction5609DFB2",
        "AuthenticationCallbackFunctionServiceRole61723CF9",
        "AuthenticationCallbackFunctionServiceRoleDefaultPolicy37086A98",
        "AuthenticationLambdaLogGroup19222ECD",
        "AuthenticationLoginFunction437FA7C5",
        "AuthenticationLoginFunctionServiceRole94D9E728",
        "AuthenticationLoginFunctionServiceRoleDefaultPolicy5E3D4A3F",
        "AuthenticationLogoutFunctionA1203699",
        "AuthenticationLogoutFunctionServiceRoleCD61B4D8",
        "AuthenticationLogoutFunctionServiceRoleDefaultPolicy9FA1134D",
        "AuthenticationRefreshFunctionFCC28868",
        "AuthenticationRefreshFunctionServiceRole6AE29D0E",
        "AuthenticationRefreshFunctionServiceRoleDefaultPolicy67A50C9C",
        "AuthenticationSessionFunction0FE287BB",
        "AuthenticationSessionFunctionServiceRole16CB85D6",
        "AuthenticationSessionFunctionServiceRoleDefaultPolicyDAEECFC3",
        "AuthorizationLambdaLogGroupA5EAC65C",
        "AuthorizationSessionFunction2E99C15E",
        "AuthorizationSessionFunctionServiceRoleA18AED51",
        "AuthorizationSessionFunctionServiceRoleDefaultPolicy0E788722",
        "AuthorizationSessionFunctionSessionAuthorizerInvokePermissionD4C58886",
        "HttpApiF5A9A8A7",
        "LambdaErrorAlarm646BFA4C",
        "LambdaThrottleAlarmA29C5C15",
        "SessionAuthorizer15127555",
    }
