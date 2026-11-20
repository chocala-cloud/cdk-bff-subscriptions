from pathlib import Path
from typing import Any

import pytest
from aws_cdk.assertions import Template

from tests.support.factory.config import create_config
from tests.support.stacks import create_stacks

pytestmark = pytest.mark.infra


def _output(stack_name: str, output_name: str) -> dict[str, Any]:
    return {"Fn::GetStackOutput": {"StackName": stack_name, "Region": "eu-west-1", "OutputName": output_name}}


_HTTP_API_ID = _output("BffSubscriptions-development", "PublishOutputRefHttpApiF5A9A8A73B77AB98")
_SESSION_AUTHORIZER_ID = _output("BffSubscriptionsAuth-development", "PublishOutputRefSessionAuthorizer151275557C5D6BB9")


def _ssm(template: Template, path: str) -> dict[str, str]:
    names = [name for name, parameter in template.to_json()["Parameters"].items() if parameter["Default"] == path]
    assert len(names) == 1, f"the stack does not read {path} exactly once"
    return {"Ref": names[0]}


@pytest.fixture
def dev(tmp_path: Path) -> Template:
    return Template.from_stack(create_stacks(create_config(), tmp_path).identity_routes)


@pytest.fixture
def prod(tmp_path: Path) -> Template:
    return Template.from_stack(create_stacks(create_config(env="PRODUCTION"), tmp_path).identity_routes)


def test_owns_one_route_its_integration_and_its_permission(dev: Template) -> None:
    dev.resource_count_is("AWS::ApiGatewayV2::Route", 1)
    dev.resource_count_is("AWS::ApiGatewayV2::Integration", 1)
    dev.resource_count_is("AWS::Lambda::Permission", 1)
    dev.resource_count_is("AWS::Lambda::Function", 0)


def test_route_sits_behind_the_session_authorizer_of_the_bff_api(dev: Template) -> None:
    (route,) = dev.find_resources("AWS::ApiGatewayV2::Route").values()

    properties = route["Properties"]
    assert (properties["RouteKey"], properties["ApiId"], properties["AuthorizationType"], properties["AuthorizerId"]) == (
        "GET /v1/identities/me",
        _HTTP_API_ID,
        "CUSTOM",
        _SESSION_AUTHORIZER_ID,
    )


def test_route_proxies_to_the_core_function_and_may_invoke_only_it_on_its_path(dev: Template) -> None:
    function_arn = _ssm(dev, "/avila-labs/development/cdk-modulith-core/identity/get-identity-function-arn")
    (route,) = dev.find_resources("AWS::ApiGatewayV2::Route").values()
    ((integration_id, integration),) = dev.find_resources("AWS::ApiGatewayV2::Integration").items()
    (permission,) = dev.find_resources("AWS::Lambda::Permission").values()

    assert route["Properties"]["Target"] == {"Fn::Join": ["", ["integrations/", {"Ref": integration_id}]]}
    assert (
        integration["Properties"]["IntegrationUri"],
        integration["Properties"]["IntegrationType"],
        integration["Properties"]["PayloadFormatVersion"],
    ) == (
        function_arn,
        "AWS_PROXY",
        "2.0",
    )
    assert permission["Properties"] == {
        "Action": "lambda:InvokeFunction",
        "FunctionName": function_arn,
        "Principal": "apigateway.amazonaws.com",
        "SourceArn": {"Fn::Join": ["", ["arn:aws:execute-api:eu-west-1:111111111111:", _HTTP_API_ID, "/*/*/v1/identities/me"]]},
    }


def test_production_reads_only_its_production_parameter(prod: Template) -> None:
    paths = {parameter["Default"] for parameter in prod.to_json()["Parameters"].values() if parameter["Default"].startswith("/avila-labs/")}

    assert paths == {"/avila-labs/production/cdk-modulith-core/identity/get-identity-function-arn"}


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {
        "GetIdentityRouteFAA2ED89",
        "GetIdentityRouteGetIdentityIntegration1DF69B86",
        "GetIdentityRouteGetIdentityIntegrationPermissionC6D15222",
    }
