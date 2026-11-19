from pathlib import Path
from typing import Any

import pytest
from aws_cdk.assertions import Template

from tests.support.factory.config import create_config
from tests.support.stacks import create_stacks

pytestmark = pytest.mark.infra

_ROUTES = {
    "GET /auth/login": "/auth/login",
    "GET /auth/callback": "/auth/callback",
    "GET /auth/session": "/auth/session",
    "POST /auth/refresh": "/auth/refresh",
    "POST /auth/logout": "/auth/logout",
}


def _bff_output(output_name: str) -> dict[str, Any]:
    return {"Fn::GetStackOutput": {"StackName": "BffSubscriptions-development", "Region": "eu-west-1", "OutputName": output_name}}


_HTTP_API_ID = _bff_output("PublishOutputRefHttpApiF5A9A8A73B77AB98")
_AUTHENTICATION_FUNCTION_ARN = _bff_output("PublishOutputFnGetAttAuthenticationFunction0FEDB908Arn96989D48")


@pytest.fixture
def dev(tmp_path: Path) -> Template:
    return Template.from_stack(create_stacks(create_config(), tmp_path).auth_routes)


def test_owns_the_five_authentication_routes_their_shared_integration_and_nothing_else(dev: Template) -> None:
    dev.resource_count_is("AWS::ApiGatewayV2::Route", 5)
    dev.resource_count_is("AWS::ApiGatewayV2::Integration", 1)
    dev.resource_count_is("AWS::Lambda::Permission", 5)
    dev.resource_count_is("AWS::Lambda::Function", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Authorizer", 0)


def test_routes_are_exactly_the_open_authentication_routes_of_the_bff_api(dev: Template) -> None:
    routes = [route["Properties"] for route in dev.find_resources("AWS::ApiGatewayV2::Route").values()]

    assert sorted((route["RouteKey"], route["AuthorizationType"], route["ApiId"] == _HTTP_API_ID) for route in routes) == [
        ("GET /auth/callback", "NONE", True),
        ("GET /auth/login", "NONE", True),
        ("GET /auth/session", "NONE", True),
        ("POST /auth/logout", "NONE", True),
        ("POST /auth/refresh", "NONE", True),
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


def test_api_may_invoke_the_authentication_function_only_on_the_five_paths(dev: Template) -> None:
    permissions = [permission["Properties"] for permission in dev.find_resources("AWS::Lambda::Permission").values()]

    assert sorted(permissions, key=lambda permission: str(permission["SourceArn"])) == [
        {
            "Action": "lambda:InvokeFunction",
            "FunctionName": _AUTHENTICATION_FUNCTION_ARN,
            "Principal": "apigateway.amazonaws.com",
            "SourceArn": {"Fn::Join": ["", ["arn:aws:execute-api:eu-west-1:111111111111:", _HTTP_API_ID, f"/*/*{path}"]]},
        }
        for path in sorted(_ROUTES.values())
    ]


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {
        "AuthenticationCallbackRoute157A90CE",
        "AuthenticationCallbackRouteAuthenticationIntegrationPermission559C9DDB",
        "AuthenticationLoginRoute6CA7E413",
        "AuthenticationLoginRouteAuthenticationIntegration804C9B07",
        "AuthenticationLoginRouteAuthenticationIntegrationPermission094BAD78",
        "AuthenticationLogoutRouteAuthenticationIntegrationPermissionFBEC01B9",
        "AuthenticationLogoutRouteBC69F583",
        "AuthenticationRefreshRoute2A88F02D",
        "AuthenticationRefreshRouteAuthenticationIntegrationPermissionF26C6BEF",
        "AuthenticationSessionRoute3FC45FD7",
        "AuthenticationSessionRouteAuthenticationIntegrationPermission9E13B95E",
    }
