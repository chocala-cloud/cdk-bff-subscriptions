import json
from dataclasses import dataclass
from typing import Any, cast

from aws_cdk import RemovalPolicy, Stack, Tags
from aws_cdk.aws_apigatewayv2 import CfnStage, HttpStage, IHttpApi, ThrottleSettings
from aws_cdk.aws_logs import LogGroup, RetentionDays
from constructs import Construct

from infra.config.environment import EnvironmentConfig


@dataclass(frozen=True)
class RouteThrottle:
    route_key: str
    rate_limit: int
    burst_limit: int


class BffSubscriptionsStageStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment_config: EnvironmentConfig,
        http_api: IHttpApi,
        route_throttles: tuple[RouteThrottle, ...],
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        api_access_log_group = LogGroup(
            self,
            "ApiAccessLogGroup",
            log_group_name=f"/avila-labs/{environment_config.env_slug}/bff-subscriptions-api-access-log-group",
            retention=RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )

        default_stage = HttpStage(
            self,
            "DefaultStage",
            http_api=http_api,
            auto_deploy=True,
            throttle=ThrottleSettings(rate_limit=100, burst_limit=200),
        )
        cfn_stage = cast(CfnStage, default_stage.node.default_child)
        cfn_stage.access_log_settings = CfnStage.AccessLogSettingsProperty(
            destination_arn=api_access_log_group.log_group_arn,
            format=json.dumps(
                {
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
            ),
        )
        cfn_stage.route_settings = {
            throttle.route_key: {"ThrottlingBurstLimit": throttle.burst_limit, "ThrottlingRateLimit": throttle.rate_limit}
            for throttle in route_throttles
        }

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
