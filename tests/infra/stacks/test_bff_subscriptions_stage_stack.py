import json
from pathlib import Path
from typing import Any

import pytest
from aws_cdk.assertions import Match, Template

from tests.support.factory.config import create_config
from tests.support.stacks import create_stacks

pytestmark = pytest.mark.infra

_HTTP_API_ID = {
    "Fn::GetStackOutput": {
        "StackName": "BffSubscriptions-development",
        "Region": "eu-west-1",
        "OutputName": "PublishOutputRefHttpApiF5A9A8A73B77AB98",
    }
}


def _stage(template: Template) -> dict[str, Any]:
    stages = template.find_resources("AWS::ApiGatewayV2::Stage")
    assert len(stages) == 1, "expected exactly one stage"
    properties: dict[str, Any] = next(iter(stages.values()))["Properties"]
    return properties


@pytest.fixture
def dev(tmp_path: Path) -> Template:
    return Template.from_stack(create_stacks(create_config(), tmp_path).stage)


def test_owns_the_stage_and_its_access_log_group_and_nothing_else(dev: Template) -> None:
    dev.resource_count_is("AWS::ApiGatewayV2::Stage", 1)
    dev.resource_count_is("AWS::Logs::LogGroup", 1)
    dev.resource_count_is("AWS::ApiGatewayV2::Route", 0)


def test_stage_is_the_auto_deployed_default_stage_of_the_bff_api(dev: Template) -> None:
    stage = _stage(dev)

    assert (stage["ApiId"], stage["StageName"], stage["AutoDeploy"]) == (_HTTP_API_ID, "$default", True)


def test_stage_throttles_every_route_and_the_auth_routes_harder(dev: Template) -> None:
    auth_route_throttle = {"ThrottlingBurstLimit": 40, "ThrottlingRateLimit": 20}

    stage = _stage(dev)

    assert stage["DefaultRouteSettings"] == {"ThrottlingBurstLimit": 200, "ThrottlingRateLimit": 100}
    assert stage["RouteSettings"] == {
        "GET /auth/login": auth_route_throttle,
        "GET /auth/callback": auth_route_throttle,
        "GET /auth/session": auth_route_throttle,
        "POST /auth/refresh": auth_route_throttle,
        "POST /auth/logout": auth_route_throttle,
    }


def test_access_logs_go_to_their_log_group_as_json_without_headers_or_cookies(dev: Template) -> None:
    access_log_settings = _stage(dev)["AccessLogSettings"]

    assert access_log_settings["DestinationArn"] == {"Fn::GetAtt": ["ApiAccessLogGroupCEA70788", "Arn"]}
    assert json.loads(access_log_settings["Format"]) == {
        "requestId": "$context.requestId",
        "requestTime": "$context.requestTime",
        "sourceIp": "$context.identity.sourceIp",
        "httpMethod": "$context.httpMethod",
        "routeKey": "$context.routeKey",
        "status": "$context.status",
        "responseLength": "$context.responseLength",
        "responseLatency": "$context.responseLatency",
        "authorizerError": "$context.authorizer.error",
        "integrationStatus": "$context.integration.status",
        "integrationError": "$context.integration.error",
        "errorMessage": "$context.error.message",
    }


def test_access_log_group_keeps_a_month_and_goes_with_the_stack(dev: Template) -> None:
    dev.has_resource(
        "AWS::Logs::LogGroup",
        {
            "Properties": Match.object_like(
                {"LogGroupName": "/avila-labs/development/bff-subscriptions-api-access-log-group", "RetentionInDays": 30}
            ),
            "DeletionPolicy": "Delete",
            "UpdateReplacePolicy": "Delete",
        },
    )


def test_resources_are_tagged(dev: Template) -> None:
    tags = {"Environment": "DEVELOPMENT", "ManagedBy": "cdk", "Project": "cdk-bff-subscriptions"}

    (log_group,) = dev.find_resources("AWS::Logs::LogGroup").values()

    assert _stage(dev)["Tags"] == tags
    assert log_group["Properties"]["Tags"] == [{"Key": key, "Value": value} for key, value in sorted(tags.items())]


def test_logical_ids_never_change(dev: Template) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.to_json()["Resources"]) == {"ApiAccessLogGroupCEA70788", "DefaultStageEE28A986"}
