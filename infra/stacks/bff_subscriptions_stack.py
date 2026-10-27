from pathlib import Path
from typing import Any

from aws_cdk import Duration, RemovalPolicy, Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpApi
from aws_cdk.aws_lambda import Architecture, Code, Function, LoggingFormat, Runtime
from aws_cdk.aws_logs import LogGroup, RetentionDays
from aws_cdk.aws_ssm import StringParameter
from constructs import Construct

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_data_stack import SessionStorage, WebClient


class BffSubscriptionsStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment_config: EnvironmentConfig,
        code_path: Path,
        session_storage: SessionStorage,
        web_client: WebClient,
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        http_api = HttpApi(self, "HttpApi", api_name=f"bff-subscriptions-{environment_config.env_slug}")

        StringParameter(
            self,
            "ApiUrlParameter",
            parameter_name=f"/avila-labs/{environment_config.env_slug}/cdk-bff-subscriptions/api-url",
            string_value=http_api.api_endpoint,
        )

        authentication_lambda_log_group = LogGroup(
            self,
            "AuthenticationLambdaLogGroup",
            log_group_name=f"/avila-labs/{environment_config.env_slug}/bff-subscriptions-authentication-lambda-log-group",
            retention=RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )

        authentication_login_function = Function(
            self,
            "AuthenticationLoginFunction",
            function_name=f"bff-subscriptions-authentication-login-function-{environment_config.env_slug}",
            runtime=Runtime.PYTHON_3_14,
            architecture=Architecture.ARM_64,
            handler="bff_subscriptions.lambdas.login_function.handler",
            code=Code.from_asset(str(code_path)),
            memory_size=512,
            timeout=Duration.seconds(10),
            logging_format=LoggingFormat.JSON,
            log_group=authentication_lambda_log_group,
            environment={
                "ENV_SLUG": environment_config.env_slug,
                "SESSIONS_TABLE_NAME": session_storage.table.table_name,
                "SESSION_KEY_ARN": session_storage.key.key_arn,
                "COGNITO_CLIENT_ID": web_client.client.user_pool_client_id,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
            },
        )
        session_storage.key.grant(authentication_login_function, "kms:Encrypt")

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
