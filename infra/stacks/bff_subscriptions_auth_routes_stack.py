from typing import Any

from aws_cdk import Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpMethod, HttpRoute, HttpRouteKey, IHttpApi
from aws_cdk.aws_apigatewayv2_integrations import HttpLambdaIntegration
from constructs import Construct

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_stack import AuthenticationFunctions
from infra.stacks.bff_subscriptions_stage_stack import RouteThrottle


class BffSubscriptionsAuthRoutesStack(Stack):
    route_throttles: tuple[RouteThrottle, ...]

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment_config: EnvironmentConfig,
        http_api: IHttpApi,
        authentication_functions: AuthenticationFunctions,
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        HttpRoute(
            self,
            "AuthenticationLoginRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/login", HttpMethod.GET),
            integration=HttpLambdaIntegration("AuthenticationLoginIntegration", authentication_functions.login),
        )
        HttpRoute(
            self,
            "AuthenticationCallbackRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/callback", HttpMethod.GET),
            integration=HttpLambdaIntegration("AuthenticationCallbackIntegration", authentication_functions.callback),
        )
        HttpRoute(
            self,
            "AuthenticationSessionRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/session", HttpMethod.GET),
            integration=HttpLambdaIntegration("AuthenticationSessionIntegration", authentication_functions.session),
        )
        HttpRoute(
            self,
            "AuthenticationRefreshRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/refresh", HttpMethod.POST),
            integration=HttpLambdaIntegration("AuthenticationRefreshIntegration", authentication_functions.refresh),
        )
        HttpRoute(
            self,
            "AuthenticationLogoutRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/logout", HttpMethod.POST),
            integration=HttpLambdaIntegration("AuthenticationLogoutIntegration", authentication_functions.logout),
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
