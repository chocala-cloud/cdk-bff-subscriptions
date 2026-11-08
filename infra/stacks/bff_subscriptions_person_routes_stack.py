from typing import Any

from aws_cdk import Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpAuthorizer, HttpMethod, HttpRoute, HttpRouteKey, IHttpApi, IHttpAuthorizer
from aws_cdk.aws_apigatewayv2_integrations import HttpLambdaIntegration
from aws_cdk.aws_lambda import Function
from aws_cdk.aws_ssm import StringParameter
from constructs import Construct

from infra.config.environment import EnvironmentConfig


class BffSubscriptionsPersonRoutesStack(Stack):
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
        create_person_function_arn = StringParameter.value_for_string_parameter(
            self, f"/avila-labs/{env_slug}/cdk-modulith-core/person/create-person-function-arn"
        )
        route_authorizer = HttpAuthorizer.from_http_authorizer_attributes(
            self, "SessionAuthorizer", authorizer_id=session_authorizer.authorizer_id, authorizer_type="CUSTOM"
        )

        # Without same_environment CDK cannot tell a token ARN is in this account and skips the invoke permission: the route answers 500
        create_person_function = Function.from_function_attributes(
            self, "CreatePersonFunction", function_arn=create_person_function_arn, same_environment=True
        )
        HttpRoute(
            self,
            "CreatePersonRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/v1/people", HttpMethod.POST),
            integration=HttpLambdaIntegration("CreatePersonIntegration", create_person_function),
            authorizer=route_authorizer,
        )

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
