from pathlib import Path
from typing import Any

import pytest
from aws_cdk.assertions import Match, Template

from infra.config.environment import EnvironmentConfig
from tests.support.factory.config import create_config
from tests.support.stacks import create_stacks

pytestmark = pytest.mark.infra

_TAG_MAP = {"Environment": "DEVELOPMENT", "ManagedBy": "cdk", "Project": "cdk-bff-subscriptions"}


def _synth(config: EnvironmentConfig, code_path: Path) -> Template:
    return Template.from_stack(create_stacks(config, code_path).bff)


def _parameters(template: Template) -> dict[str, Any]:
    return {resource["Properties"]["Name"]: resource["Properties"]["Value"] for resource in template.find_resources("AWS::SSM::Parameter").values()}


@pytest.fixture
def dev(tmp_path: Path) -> Template:
    return _synth(create_config(), tmp_path)


@pytest.fixture
def prod(tmp_path: Path) -> Template:
    return _synth(create_config(env="PRODUCTION"), tmp_path)


def test_owns_the_api_and_its_two_parameters_but_no_function_authorizer_route_or_stage(dev: Template) -> None:
    dev.resource_count_is("AWS::ApiGatewayV2::Api", 1)
    dev.resource_count_is("AWS::SSM::Parameter", 2)
    dev.resource_count_is("AWS::ApiGatewayV2::Stage", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Authorizer", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Route", 0)
    dev.resource_count_is("AWS::ApiGatewayV2::Integration", 0)
    dev.resource_count_is("AWS::Lambda::Function", 0)


def test_http_api_is_an_http_api_without_cors(dev: Template) -> None:
    dev.has_resource_properties(
        "AWS::ApiGatewayV2::Api",
        {"Name": "bff-subscriptions-development", "ProtocolType": "HTTP", "CorsConfiguration": Match.absent()},
    )


def test_publishes_the_api_url_and_the_api_id_and_nothing_else(dev: Template) -> None:
    assert _parameters(dev) == {
        "/avila-labs/development/cdk-bff-subscriptions/api-url": {"Fn::GetAtt": ["HttpApiF5A9A8A7", "ApiEndpoint"]},
        "/avila-labs/development/cdk-bff-subscriptions/web-api/api-id": {"Ref": "HttpApiF5A9A8A7"},
    }


def test_production_publishes_its_own_parameters(prod: Template) -> None:
    assert set(_parameters(prod)) == {
        "/avila-labs/production/cdk-bff-subscriptions/api-url",
        "/avila-labs/production/cdk-bff-subscriptions/web-api/api-id",
    }


@pytest.mark.parametrize("resource_type", ["AWS::ApiGatewayV2::Api", "AWS::SSM::Parameter"], ids=["api", "parameter"])
def test_resources_are_tagged(dev: Template, resource_type: str) -> None:
    resources = dev.find_resources(resource_type)
    assert resources, f"no {resource_type} in the template: the tag check would be vacuous"

    assert [resource["Properties"]["Tags"] for resource in resources.values()] == [_TAG_MAP] * len(resources)


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {
        "ApiIdParameterB232BD71",
        "ApiUrlParameterF80EB5D4",
        "HttpApiF5A9A8A7",
    }
