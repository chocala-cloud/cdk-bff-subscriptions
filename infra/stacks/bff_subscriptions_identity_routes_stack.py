from typing import Any

from aws_cdk import Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpAuthorizer, HttpMethod, HttpRouteKey, IHttpApi, IHttpAuthorizer
from aws_cdk.aws_apigatewayv2_integrations import HttpLambdaIntegration
from aws_cdk.aws_lambda import Function
from aws_cdk.aws_ssm import StringParameter
from constructs import Construct

from infra.config.environment import EnvironmentConfig
from infra.web_api_route import WebApiRoute


class BffSubscriptionsIdentityRoutesStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment_config: EnvironmentConfig,
        http_api: IHttpApi,
        session_authorizer: IHttpAuthorizer,
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        env_slug = environment_config.env_slug
        get_identity_function_arn = StringParameter.value_for_string_parameter(
            self, f"/avila-labs/{env_slug}/cdk-modulith-core/identity/get-identity-function-arn"
        )
        route_authorizer = HttpAuthorizer.from_http_authorizer_attributes(
            self, "SessionAuthorizer", authorizer_id=session_authorizer.authorizer_id, authorizer_type="CUSTOM"
        )

        # Without same_environment CDK cannot tell a token ARN is in this account and skips the invoke permission: the route answers 500
        get_identity_function = Function.from_function_attributes(
            self, "GetIdentityFunction", function_arn=get_identity_function_arn, same_environment=True
        )
        WebApiRoute(
            self,
            "GetIdentityRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/v1/identities/me", HttpMethod.GET),
            integration=HttpLambdaIntegration("GetIdentityIntegration", get_identity_function),
            authorizer=route_authorizer,
        )

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
