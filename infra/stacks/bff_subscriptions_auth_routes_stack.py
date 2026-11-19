from typing import Any

from aws_cdk import Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpMethod, HttpRouteKey, IHttpApi
from aws_cdk.aws_apigatewayv2_integrations import HttpLambdaIntegration
from aws_cdk.aws_lambda import IFunction
from constructs import Construct

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_stage_stack import RouteThrottle
from infra.web_api_route import WebApiRoute


class BffSubscriptionsAuthRoutesStack(Stack):
    route_throttles: tuple[RouteThrottle, ...]

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment_config: EnvironmentConfig,
        http_api: IHttpApi,
        authentication_function: IFunction,
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        authentication_integration = HttpLambdaIntegration("AuthenticationIntegration", authentication_function)

        WebApiRoute(
            self,
            "AuthenticationLoginRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/login", HttpMethod.GET),
            integration=authentication_integration,
        )
        WebApiRoute(
            self,
            "AuthenticationCallbackRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/callback", HttpMethod.GET),
            integration=authentication_integration,
        )
        WebApiRoute(
            self,
            "AuthenticationSessionRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/session", HttpMethod.GET),
            integration=authentication_integration,
        )
        WebApiRoute(
            self,
            "AuthenticationRefreshRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/refresh", HttpMethod.POST),
            integration=authentication_integration,
        )
        WebApiRoute(
            self,
            "AuthenticationLogoutRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/logout", HttpMethod.POST),
            integration=authentication_integration,
        )

        self.route_throttles = (
            RouteThrottle(route_key="GET /auth/login", rate_limit=20, burst_limit=40),
            RouteThrottle(route_key="GET /auth/callback", rate_limit=20, burst_limit=40),
            RouteThrottle(route_key="GET /auth/session", rate_limit=20, burst_limit=40),
            RouteThrottle(route_key="POST /auth/refresh", rate_limit=20, burst_limit=40),
            RouteThrottle(route_key="POST /auth/logout", rate_limit=20, burst_limit=40),
        )

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
