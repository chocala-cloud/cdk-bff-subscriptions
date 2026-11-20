from typing import Any

from aws_cdk import Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpApi
from aws_cdk.aws_ssm import StringParameter
from constructs import Construct

from infra.config.environment import EnvironmentConfig


class BffSubscriptionsStack(Stack):
    http_api: HttpApi

    def __init__(self, scope: Construct, construct_id: str, *, environment_config: EnvironmentConfig, **kwargs: Any) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # BffSubscriptionsStage owns the $default stage: a default stage created here would clash with it
        http_api = HttpApi(self, "HttpApi", api_name=f"bff-subscriptions-{environment_config.env_slug}", create_default_stage=False)

        StringParameter(
            self,
            "ApiUrlParameter",
            parameter_name=f"/avila-labs/{environment_config.env_slug}/cdk-bff-subscriptions/api-url",
            string_value=http_api.api_endpoint,
        )
        StringParameter(
            self,
            "ApiIdParameter",
            parameter_name=f"/avila-labs/{environment_config.env_slug}/cdk-bff-subscriptions/web-api/api-id",
            string_value=http_api.api_id,
        )

        self.http_api = http_api

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
