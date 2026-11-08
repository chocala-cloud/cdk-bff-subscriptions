from pathlib import Path
from typing import Any

import pytest
from aws_cdk.assertions import Template

from tests.support.factory.config import create_config
from tests.support.stacks import create_stacks

pytestmark = pytest.mark.infra

_ROUTES = {
    "GET /auth/login": ("/auth/login", "PublishOutputFnGetAttAuthenticationLoginFunction437FA7C5ArnE5F483FD"),
    "GET /auth/callback": ("/auth/callback", "PublishOutputFnGetAttAuthenticationCallbackFunction5609DFB2Arn5139F7FD"),
    "GET /auth/session": ("/auth/session", "PublishOutputFnGetAttAuthenticationSessionFunction0FE287BBArn2DB534A8"),
    "POST /auth/refresh": ("/auth/refresh", "PublishOutputFnGetAttAuthenticationRefreshFunctionFCC28868Arn011C6C3D"),
    "POST /auth/logout": ("/auth/logout", "PublishOutputFnGetAttAuthenticationLogoutFunctionA1203699Arn0D57809A"),
}


def _bff_output(output_name: str) -> dict[str, Any]:
    return {"Fn::GetStackOutput": {"StackName": "BffSubscriptions-development", "Region": "eu-west-1", "OutputName": output_name}}


_HTTP_API_ID = _bff_output("PublishOutputRefHttpApiF5A9A8A73B77AB98")


@pytest.fixture
def dev(tmp_path: Path) -> Template:
    return Template.from_stack(create_stacks(create_config(), tmp_path).auth_routes)


def test_owns_the_five_authentication_routes_and_nothing_else(dev: Template) -> None:
    dev.resource_count_is("AWS::ApiGatewayV2::Route", 5)
    dev.resource_count_is("AWS::ApiGatewayV2::Integration", 5)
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


@pytest.mark.parametrize("route_key", list(_ROUTES))
def test_route_proxies_to_its_function_and_may_invoke_only_it_on_its_path(dev: Template, route_key: str) -> None:
    path, function_output = _ROUTES[route_key]
    function_arn = _bff_output(function_output)
    (route,) = dev.find_resources("AWS::ApiGatewayV2::Route", {"Properties": {"RouteKey": route_key}}).values()
    integrations = dev.find_resources("AWS::ApiGatewayV2::Integration", {"Properties": {"IntegrationUri": function_arn}})
    permissions = dev.find_resources("AWS::Lambda::Permission", {"Properties": {"FunctionName": function_arn}})

    ((integration_id, integration),) = integrations.items()
    assert route["Properties"]["Target"] == {"Fn::Join": ["", ["integrations/", {"Ref": integration_id}]]}
    assert (integration["Properties"]["IntegrationType"], integration["Properties"]["PayloadFormatVersion"]) == ("AWS_PROXY", "2.0")
    assert [permission["Properties"] for permission in permissions.values()] == [
        {
            "Action": "lambda:InvokeFunction",
            "FunctionName": function_arn,
            "Principal": "apigateway.amazonaws.com",
            "SourceArn": {"Fn::Join": ["", ["arn:aws:execute-api:eu-west-1:111111111111:", _HTTP_API_ID, f"/*/*{path}"]]},
        }
    ]


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {
        "AuthenticationCallbackRoute157A90CE",
        "AuthenticationCallbackRouteAuthenticationCallbackIntegration1E7B7194",
        "AuthenticationCallbackRouteAuthenticationCallbackIntegrationPermission0E3B6C35",
        "AuthenticationLoginRoute6CA7E413",
        "AuthenticationLoginRouteAuthenticationLoginIntegration765F7D57",
        "AuthenticationLoginRouteAuthenticationLoginIntegrationPermissionC677AA81",
        "AuthenticationLogoutRouteAuthenticationLogoutIntegration67E2406B",
        "AuthenticationLogoutRouteAuthenticationLogoutIntegrationPermission75187787",
        "AuthenticationLogoutRouteBC69F583",
        "AuthenticationRefreshRoute2A88F02D",
        "AuthenticationRefreshRouteAuthenticationRefreshIntegration88BDFB54",
        "AuthenticationRefreshRouteAuthenticationRefreshIntegrationPermission9F4B34EC",
        "AuthenticationSessionRoute3FC45FD7",
        "AuthenticationSessionRouteAuthenticationSessionIntegrationCC188D8B",
        "AuthenticationSessionRouteAuthenticationSessionIntegrationPermission20A32E08",
    }
