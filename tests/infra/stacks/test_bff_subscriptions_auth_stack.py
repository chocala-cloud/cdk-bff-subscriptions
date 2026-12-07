import importlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from aws_cdk.assertions import Match, Template

from infra.config.environment import EnvironmentConfig
from tests.support.factory.config import TEST_EXTRA_CALLBACK_URL, TEST_EXTRA_LOGOUT_URL, create_config
from tests.support.stacks import create_stacks

pytestmark = pytest.mark.infra

_TAG_LIST = [
    {"Key": "Environment", "Value": "DEVELOPMENT"},
    {"Key": "ManagedBy", "Value": "cdk"},
    {"Key": "Project", "Value": "cdk-bff-subscriptions"},
]
_TAG_MAP = {"Environment": "DEVELOPMENT", "ManagedBy": "cdk", "Project": "cdk-bff-subscriptions"}
_AUTHENTICATION = "bff-subscriptions-authentication-function-development"
_AUTHORIZATION = "bff-subscriptions-authorization-session-function-development"
_AUTHORIZATION_ORIGIN = "bff-subscriptions-authorization-origin-function-development"
_ORIGIN_VERIFY_MODE = "/avila-labs/development/cdk-platform-infra/waf/origin-verify-mode"
_ORIGIN_VERIFY_SECRET_NAME = "/avila-labs/development/cdk-platform-infra/waf/origin-verify-secret-name"  # noqa: S105  # an SSM path, not a secret
_XRAY = {"Action": ["xray:PutTelemetryRecords", "xray:PutTraceSegments"], "Effect": "Allow", "Resource": "*"}
_ROUTES = {
    "GET /auth/login": "/auth/login",
    "GET /auth/callback": "/auth/callback",
    "GET /auth/session": "/auth/session",
    "POST /auth/refresh": "/auth/refresh",
    "POST /auth/logout": "/auth/logout",
    "GET /v1/identities/me": "/v1/identities/me",
}


def _output(stack_name: str, output_name: str) -> dict[str, Any]:
    return {"Fn::GetStackOutput": {"StackName": stack_name, "Region": "eu-west-1", "OutputName": output_name}}


_HTTP_API_ID = _output("BffSubscriptions-development", "PublishOutputRefHttpApiF5A9A8A73B77AB98")
_SESSION_KEY_ARN = _output("BffSubscriptionsData-development", "PublishOutputFnGetAttSessionKey0FE01E29Arn7B6273FF")
_LOGIN_STATE_SECRET_ARN = _output("BffSubscriptionsData-development", "PublishOutputRefLoginStateSecretBE3E3CC63045822E")
_SESSIONS_TABLE_NAME = _output("BffSubscriptionsData-development", "PublishOutputRefSessionsTable7C3020240F8C8DEA")
_SESSIONS_TABLE_ARN = _output("BffSubscriptionsData-development", "PublishOutputFnGetAttSessionsTable7C302024Arn5DD9B45F")
_IDENTITIES_TABLE_ARN = _output("BffSubscriptionsData-development", "PublishOutputFnGetAttIdentitiesTableCD62DAD4Arn635DB4EF")
_IDENTITIES_BY_IDENTITY_ID = {"Fn::Join": ["", [_IDENTITIES_TABLE_ARN, "/index/byIdentityId"]]}
_COGNITO_CLIENT_ID = _output("BffSubscriptionsData-development", "PublishOutputRefBffSubscriptionsUserPoolClientE0AE49ADD5B47D3F")
_CLIENT_SECRET_ARN = _output("BffSubscriptionsData-development", "PublishOutputRefBffSubscriptionsCognitoClientSecret95646593681221CE")
_AUTHENTICATION_FUNCTION_ARN = {"Fn::GetAtt": ["AuthenticationFunction0FEDB908", "Arn"]}
_WHEN_ENFORCED = (
    {"Fn::If": ["OriginVerifyEnforced", "CUSTOM", "NONE"]},
    {"Fn::If": ["OriginVerifyEnforced", {"Ref": "OriginAuthorizer9E0AE77B"}, {"Ref": "AWS::NoValue"}]},
)


def _synth(config: EnvironmentConfig, code_path: Path) -> Template:
    return Template.from_stack(create_stacks(config, code_path).auth)


def _function(template: Template, function_name: str) -> Mapping[str, Any]:
    functions = template.find_resources("AWS::Lambda::Function", {"Properties": {"FunctionName": function_name}})
    assert len(functions) == 1, f"expected exactly one function named {function_name}"
    return next(iter(functions.values()))


def _statements(template: Template, function_name: str) -> list[dict[str, Any]]:
    role = _function(template, function_name)["Properties"]["Role"]["Fn::GetAtt"][0]
    policies = [policy for policy in template.find_resources("AWS::IAM::Policy").values() if policy["Properties"]["Roles"] == [{"Ref": role}]]
    assert len(policies) == 1, f"expected exactly one policy on the role of {function_name}"
    statements: list[dict[str, Any]] = policies[0]["Properties"]["PolicyDocument"]["Statement"]
    return statements


def _allow(action: str | list[str], resource: Mapping[str, Any] | list[Mapping[str, Any]]) -> dict[str, Any]:
    return {"Action": action, "Effect": "Allow", "Resource": resource}


def _authorizer(template: Template, name: str) -> Mapping[str, Any]:
    authorizers = template.find_resources("AWS::ApiGatewayV2::Authorizer", {"Properties": {"Name": name}})
    assert len(authorizers) == 1, f"expected exactly one authorizer named {name}"
    return next(iter(authorizers.values()))


def _origin_secret_arn(template: Template) -> dict[str, Any]:
    return {"Fn::Join": ["", ["arn:aws:secretsmanager:eu-west-1:111111111111:secret:", _ssm(template, _ORIGIN_VERIFY_SECRET_NAME), "-??????"]]}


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


def test_owns_the_functions_the_authorizers_the_authentication_routes_and_their_alarms_but_no_api_or_stage(dev: Template) -> None:
    dev.resource_count_is("AWS::ApiGatewayV2::Api", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Stage", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Authorizer", 2)
    dev.resource_count_is("AWS::ApiGatewayV2::Route", 6)
    dev.resource_count_is("AWS::ApiGatewayV2::Integration", 1)
    dev.resource_count_is("AWS::Lambda::Permission", 8)
    dev.resource_count_is("AWS::SSM::Parameter", 1)
    dev.resource_count_is("AWS::Lambda::Function", 3)
    dev.resource_count_is("AWS::IAM::Role", 3)
    dev.resource_count_is("AWS::IAM::Policy", 3)
    dev.resource_count_is("AWS::Logs::LogGroup", 3)
    dev.resource_count_is("AWS::SNS::Topic", 1)
    dev.resource_count_is("AWS::CloudWatch::Alarm", 3)


def test_publishes_the_session_authorizer_id_and_nothing_else(dev: Template) -> None:
    assert _parameters(dev) == {
        "/avila-labs/development/cdk-bff-subscriptions/web-api/session-authorizer-id": {"Ref": "SessionAuthorizer15127555"},
    }


def test_production_publishes_its_own_parameters(prod: Template) -> None:
    assert set(_parameters(prod)) == {"/avila-labs/production/cdk-bff-subscriptions/web-api/session-authorizer-id"}


def test_origin_verify_is_enforced_only_when_the_platform_says_enforce(dev: Template) -> None:
    assert dev.to_json()["Conditions"] == {"OriginVerifyEnforced": {"Fn::Equals": [_ssm(dev, _ORIGIN_VERIFY_MODE), "enforce"]}}


def test_session_authorizer_is_a_simple_lambda_authorizer_cached_per_cookie_and_per_origin_header_when_enforced(dev: Template) -> None:
    assert _authorizer(dev, "session")["Properties"] == {
        "ApiId": _HTTP_API_ID,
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
        "IdentitySource": {
            "Fn::If": [
                "OriginVerifyEnforced",
                ["$request.header.cookie", "$request.header.x-amzn-waf-origin-verify"],
                ["$request.header.cookie"],
            ]
        },
        "EnableSimpleResponses": True,
        "AuthorizerResultTtlInSeconds": 300,
    }


def test_origin_authorizer_is_a_simple_lambda_authorizer_cached_per_origin_header(dev: Template) -> None:
    assert _authorizer(dev, "origin")["Properties"] == {
        "ApiId": _HTTP_API_ID,
        "Name": "origin",
        "AuthorizerType": "REQUEST",
        "AuthorizerPayloadFormatVersion": "2.0",
        "AuthorizerUri": {
            "Fn::Join": [
                "",
                [
                    "arn:aws:apigateway:eu-west-1:lambda:path/2015-03-31/functions/",
                    {"Fn::GetAtt": ["AuthorizationOriginFunction624013ED", "Arn"]},
                    "/invocations",
                ],
            ]
        },
        "IdentitySource": ["$request.header.x-amzn-waf-origin-verify"],
        "EnableSimpleResponses": True,
        "AuthorizerResultTtlInSeconds": 300,
    }


def test_only_the_origin_authorizer_of_the_api_can_invoke_the_origin_function(dev: Template) -> None:
    function = {"Fn::GetAtt": ["AuthorizationOriginFunction624013ED", "Arn"]}
    permissions = [permission["Properties"] for permission in dev.find_resources("AWS::Lambda::Permission").values()]

    invokers = [permission for permission in permissions if permission["FunctionName"] == function]

    assert invokers == [
        {
            "Action": "lambda:InvokeFunction",
            "FunctionName": function,
            "Principal": "apigateway.amazonaws.com",
            "SourceArn": {
                "Fn::Join": ["", ["arn:aws:execute-api:eu-west-1:111111111111:", _HTTP_API_ID, "/authorizers/", {"Ref": "OriginAuthorizer9E0AE77B"}]]
            },
        }
    ]


def test_only_the_session_authorizer_of_the_api_can_invoke_the_authorizer_function(dev: Template) -> None:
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
                    ["arn:aws:execute-api:eu-west-1:111111111111:", _HTTP_API_ID, "/authorizers/", {"Ref": "SessionAuthorizer15127555"}],
                ]
            },
        }
    ]


def test_authentication_routes_need_the_origin_authorizer_only_when_enforced_and_the_identity_route_the_session_one(
    dev: Template,
) -> None:
    routes = [route["Properties"] for route in dev.find_resources("AWS::ApiGatewayV2::Route").values()]

    authorizations = [(route["RouteKey"], route["AuthorizationType"], route.get("AuthorizerId"), route["ApiId"] == _HTTP_API_ID) for route in routes]

    assert sorted(authorizations, key=lambda authorization: authorization[0]) == [
        ("GET /auth/callback", *_WHEN_ENFORCED, True),
        ("GET /auth/login", *_WHEN_ENFORCED, True),
        ("GET /auth/session", *_WHEN_ENFORCED, True),
        ("GET /v1/identities/me", "CUSTOM", {"Ref": "SessionAuthorizer15127555"}, True),
        ("POST /auth/logout", *_WHEN_ENFORCED, True),
        ("POST /auth/refresh", *_WHEN_ENFORCED, True),
    ]


def test_one_integration_proxies_to_the_authentication_function(dev: Template) -> None:
    (integration,) = dev.find_resources("AWS::ApiGatewayV2::Integration").values()

    assert integration["Properties"] == {
        "ApiId": _HTTP_API_ID,
        "IntegrationType": "AWS_PROXY",
        "IntegrationUri": _AUTHENTICATION_FUNCTION_ARN,
        "PayloadFormatVersion": "2.0",
    }


@pytest.mark.parametrize("route_key", list(_ROUTES))
def test_route_targets_the_shared_integration(dev: Template, route_key: str) -> None:
    (integration_id,) = dev.find_resources("AWS::ApiGatewayV2::Integration")
    (route,) = dev.find_resources("AWS::ApiGatewayV2::Route", {"Properties": {"RouteKey": route_key}}).values()

    assert route["Properties"]["Target"] == {"Fn::Join": ["", ["integrations/", {"Ref": integration_id}]]}


def test_api_may_invoke_the_authentication_function_only_on_the_six_paths(dev: Template) -> None:
    permissions = [permission["Properties"] for permission in dev.find_resources("AWS::Lambda::Permission").values()]

    invokers = [permission for permission in permissions if permission["FunctionName"] == _AUTHENTICATION_FUNCTION_ARN]

    assert sorted(invokers, key=lambda permission: str(permission["SourceArn"])) == [
        {
            "Action": "lambda:InvokeFunction",
            "FunctionName": _AUTHENTICATION_FUNCTION_ARN,
            "Principal": "apigateway.amazonaws.com",
            "SourceArn": {"Fn::Join": ["", ["arn:aws:execute-api:eu-west-1:111111111111:", _HTTP_API_ID, f"/*/*{path}"]]},
        }
        for path in sorted(_ROUTES.values())
    ]


def test_authentication_function_runs_the_artifact_on_python_314_arm64(dev: Template) -> None:
    properties = _function(dev, _AUTHENTICATION)["Properties"]

    assert (properties["Handler"], properties["Runtime"], properties["Architectures"]) == (
        "bff_subscriptions.web.lambdas.auth_function.handler",
        "python3.14",
        ["arm64"],
    )
    assert (properties["MemorySize"], properties["Timeout"]) == (1769, 10)
    assert properties["LoggingConfig"] == {"LogFormat": "JSON", "LogGroup": {"Ref": "AuthenticationLambdaLogGroup19222ECD"}}


def test_authorizer_function_runs_the_artifact_on_python_314_arm64_within_the_api_gateway_limit(dev: Template) -> None:
    properties = _function(dev, _AUTHORIZATION)["Properties"]

    assert (properties["Handler"], properties["Runtime"], properties["Architectures"]) == (
        "bff_subscriptions.web.lambdas.session_authorizer_function.handler",
        "python3.14",
        ["arm64"],
    )
    assert (properties["MemorySize"], properties["Timeout"]) == (1769, 10)
    assert properties["LoggingConfig"] == {"LogFormat": "JSON", "LogGroup": {"Ref": "AuthorizationLambdaLogGroupA5EAC65C"}}


def test_origin_function_runs_the_artifact_on_python_314_arm64_within_the_api_gateway_limit(dev: Template) -> None:
    properties = _function(dev, _AUTHORIZATION_ORIGIN)["Properties"]

    assert (properties["Handler"], properties["Runtime"], properties["Architectures"]) == (
        "bff_subscriptions.web.lambdas.origin_authorizer_function.handler",
        "python3.14",
        ["arm64"],
    )
    assert (properties["MemorySize"], properties["Timeout"]) == (1769, 10)
    assert properties["LoggingConfig"] == {"LogFormat": "JSON", "LogGroup": {"Ref": "AuthorizationOriginLambdaLogGroupD9E1A7D4"}}


@pytest.mark.parametrize("area", ["authentication", "authorization", "authorization-origin"])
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


def test_authentication_function_gets_exactly_the_environment_of_its_six_routes(dev: Template) -> None:
    zone_name = _ssm(dev, "/avila-labs/development/cdk-platform-infra/dns/zone-name")

    environment = _function(dev, _AUTHENTICATION)["Properties"]["Environment"]["Variables"]

    assert environment == {
        "SESSIONS_TABLE_NAME": _SESSIONS_TABLE_NAME,
        "LOGIN_STATE_SECRET_ARN": _LOGIN_STATE_SECRET_ARN,
        "SESSION_KEY_ARN": _SESSION_KEY_ARN,
        "COGNITO_DOMAIN": _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/domain"),
        "COGNITO_ISSUER_URL": _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/issuer-url"),
        "COGNITO_USER_POOL_ID": _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/user-pool-id"),
        "COGNITO_CLIENT_ID": _COGNITO_CLIENT_ID,
        "COGNITO_CLIENT_SECRET_ARN": _CLIENT_SECRET_ARN,
        "COGNITO_REDIRECT_URI": {"Fn::Join": ["", ["https://app.", zone_name, "/api/auth/callback"]]},
        "COGNITO_LOGOUT_URI": {"Fn::Join": ["", ["https://", zone_name]]},
        "COGNITO_EXTRA_REDIRECT_URIS": "",
        "COGNITO_EXTRA_LOGOUT_URIS": "",
        "IDENTITIES_TABLE_ARN": _IDENTITIES_TABLE_ARN,
        "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
    }


def test_authentication_function_gets_the_extra_urls_joined_by_commas(tmp_path: Path) -> None:
    config = create_config(
        extra_callback_urls=(TEST_EXTRA_CALLBACK_URL, "https://preview.test/api/auth/callback"),
        extra_logout_urls=(TEST_EXTRA_LOGOUT_URL, "https://preview.test"),
    )

    environment = _function(_synth(config, tmp_path), _AUTHENTICATION)["Properties"]["Environment"]["Variables"]

    assert (environment["COGNITO_EXTRA_REDIRECT_URIS"], environment["COGNITO_EXTRA_LOGOUT_URIS"]) == (
        "https://localhost:3001/api/auth/callback,https://preview.test/api/auth/callback",
        "http://localhost:3000,https://preview.test",
    )


def test_authorizer_function_gets_exactly_its_environment(dev: Template) -> None:
    environment = _function(dev, _AUTHORIZATION)["Properties"]["Environment"]["Variables"]

    assert environment == {
        "SESSIONS_TABLE_NAME": _SESSIONS_TABLE_NAME,
        "SESSION_KEY_ARN": _SESSION_KEY_ARN,
        "COGNITO_DOMAIN": _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/domain"),
        "COGNITO_ISSUER_URL": _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/issuer-url"),
        "COGNITO_USER_POOL_ID": _ssm(dev, "/avila-labs/development/cdk-platform-infra/cognito/user-pool-id"),
        "COGNITO_CLIENT_ID": _COGNITO_CLIENT_ID,
        "COGNITO_CLIENT_SECRET_ARN": _CLIENT_SECRET_ARN,
        "IDENTITIES_TABLE_ARN": _IDENTITIES_TABLE_ARN,
        "ORIGIN_VERIFY_MODE": _ssm(dev, _ORIGIN_VERIFY_MODE),
        "ORIGIN_VERIFY_SECRET_NAME": _ssm(dev, _ORIGIN_VERIFY_SECRET_NAME),
        "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authorization",
    }


def test_origin_function_gets_exactly_its_environment(dev: Template) -> None:
    assert _function(dev, _AUTHORIZATION_ORIGIN)["Properties"]["Environment"]["Variables"] == {
        "ORIGIN_VERIFY_MODE": _ssm(dev, _ORIGIN_VERIFY_MODE),
        "ORIGIN_VERIFY_SECRET_NAME": _ssm(dev, _ORIGIN_VERIFY_SECRET_NAME),
        "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authorization",
    }


def test_authorizer_function_can_revalidate_rewrite_sessions_update_identities_and_read_the_origin_secret_and_nothing_else(dev: Template) -> None:
    assert _statements(dev, _AUTHORIZATION) == [
        _XRAY,
        _allow("kms:Decrypt", _SESSION_KEY_ARN),
        _allow(["dynamodb:DeleteItem", "dynamodb:GetItem", "dynamodb:PutItem"], _SESSIONS_TABLE_ARN),
        _allow(["secretsmanager:DescribeSecret", "secretsmanager:GetSecretValue"], _CLIENT_SECRET_ARN),
        _allow("dynamodb:UpdateItem", _IDENTITIES_TABLE_ARN),
        _allow("dynamodb:Query", _IDENTITIES_BY_IDENTITY_ID),
        _allow("secretsmanager:GetSecretValue", _origin_secret_arn(dev)),
    ]


def test_origin_function_can_only_read_the_origin_secret(dev: Template) -> None:
    assert _statements(dev, _AUTHORIZATION_ORIGIN) == [_XRAY, _allow("secretsmanager:GetSecretValue", _origin_secret_arn(dev))]


def test_authentication_function_can_do_exactly_its_six_use_cases_on_their_resources(dev: Template) -> None:
    assert _statements(dev, _AUTHENTICATION) == [
        _XRAY,
        _allow(["secretsmanager:DescribeSecret", "secretsmanager:GetSecretValue"], [_CLIENT_SECRET_ARN, _LOGIN_STATE_SECRET_ARN]),
        _allow(["kms:Decrypt", "kms:Encrypt"], _SESSION_KEY_ARN),
        _allow(["dynamodb:DeleteItem", "dynamodb:GetItem", "dynamodb:PutItem"], _SESSIONS_TABLE_ARN),
        _allow(["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"], _IDENTITIES_TABLE_ARN),
        _allow("dynamodb:Query", _IDENTITIES_BY_IDENTITY_ID),
    ]


def test_no_statement_grants_a_wildcard(dev: Template) -> None:
    statements = _statements(dev, _AUTHENTICATION) + _statements(dev, _AUTHORIZATION) + _statements(dev, _AUTHORIZATION_ORIGIN)
    assert statements, "no statement found: the wildcard check would be vacuous"

    wildcards = [statement for statement in statements if "*" in json.dumps(statement["Action"]) or "*" in json.dumps(statement["Resource"])]

    # X-Ray has no resource-level permissions: its two actions are the only wildcard allowed, once per function
    assert wildcards == [_XRAY] * 3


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
            "Dimensions": [{"Name": "ApiId", "Value": _HTTP_API_ID}],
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
        "/avila-labs/production/cdk-platform-infra/dns/zone-name",
        "/avila-labs/production/cdk-platform-infra/waf/origin-verify-mode",
        "/avila-labs/production/cdk-platform-infra/waf/origin-verify-secret-name",
    }


@pytest.mark.parametrize(
    ("resource_type", "tags"),
    [
        ("AWS::Lambda::Function", _TAG_LIST),
        ("AWS::IAM::Role", _TAG_LIST),
        ("AWS::Logs::LogGroup", _TAG_LIST),
        ("AWS::SNS::Topic", _TAG_LIST),
        ("AWS::CloudWatch::Alarm", _TAG_LIST),
        ("AWS::SSM::Parameter", _TAG_MAP),
    ],
    ids=["function", "role", "log-group", "topic", "alarm", "parameter"],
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
        "AuthenticationCallbackRoute157A90CE",
        "AuthenticationCallbackRouteAuthenticationIntegrationPermission559C9DDB",
        "AuthenticationFunction0FEDB908",
        "AuthenticationFunctionServiceRoleD35B6451",
        "AuthenticationFunctionServiceRoleDefaultPolicyF1F5216B",
        "AuthenticationIdentityRouteAuthenticationIntegrationPermission27C7CB08",
        "AuthenticationIdentityRouteC8CE24F0",
        "AuthenticationLambdaLogGroup19222ECD",
        "AuthenticationLoginRoute6CA7E413",
        "AuthenticationLoginRouteAuthenticationIntegration804C9B07",
        "AuthenticationLoginRouteAuthenticationIntegrationPermission094BAD78",
        "AuthenticationLogoutRouteAuthenticationIntegrationPermissionFBEC01B9",
        "AuthenticationLogoutRouteBC69F583",
        "AuthenticationRefreshRoute2A88F02D",
        "AuthenticationRefreshRouteAuthenticationIntegrationPermissionF26C6BEF",
        "AuthenticationSessionRoute3FC45FD7",
        "AuthenticationSessionRouteAuthenticationIntegrationPermission9E13B95E",
        "AuthorizationLambdaLogGroupA5EAC65C",
        "AuthorizationOriginFunction624013ED",
        "AuthorizationOriginFunctionOriginAuthorizerInvokePermissionDC32FE39",
        "AuthorizationOriginFunctionServiceRoleDB43CFEE",
        "AuthorizationOriginFunctionServiceRoleDefaultPolicy541BFA81",
        "AuthorizationOriginLambdaLogGroupD9E1A7D4",
        "AuthorizationSessionFunction2E99C15E",
        "AuthorizationSessionFunctionServiceRoleA18AED51",
        "AuthorizationSessionFunctionServiceRoleDefaultPolicy0E788722",
        "AuthorizationSessionFunctionSessionAuthorizerInvokePermissionD4C58886",
        "LambdaErrorAlarm646BFA4C",
        "LambdaThrottleAlarmA29C5C15",
        "OriginAuthorizer9E0AE77B",
        "SessionAuthorizer15127555",
        "SessionAuthorizerIdParameter0B5369CA",
    }
