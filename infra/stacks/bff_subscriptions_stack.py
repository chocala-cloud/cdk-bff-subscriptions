from pathlib import Path
from typing import Any

from aws_cdk import Duration, RemovalPolicy, Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpApi, HttpMethod
from aws_cdk.aws_apigatewayv2_integrations import HttpLambdaIntegration
from aws_cdk.aws_iam import PolicyStatement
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

        self._add_authentication(http_api, environment_config, code_path, session_storage, web_client)

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")

    def _add_authentication(
        self,
        http_api: HttpApi,
        environment_config: EnvironmentConfig,
        code_path: Path,
        session_storage: SessionStorage,
        web_client: WebClient,
    ) -> None:
        env_slug = environment_config.env_slug
        cognito_domain = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/domain")
        cognito_issuer_url = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/issuer-url")
        cognito_user_pool_id = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/user-pool-id")
        app_url = StringParameter.value_for_string_parameter(
            self, f"/avila-labs/{env_slug}/web-subscriptions/chocala-web-subscriptions-{env_slug}/url"
        )
        landing_url = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/web-subscriptions/chocala-web-landing-{env_slug}/url")
        identities_table_arn = StringParameter.value_for_string_parameter(
            self, f"/avila-labs/{env_slug}/cdk-modulith-core/identity/identities-table-arn"
        )
        create_identity_function_arn = StringParameter.value_for_string_parameter(
            self, f"/avila-labs/{env_slug}/cdk-modulith-core/identity/create-identity-function-arn"
        )
        redirect_uri = f"{app_url}/api/auth/callback"

        authentication_lambda_log_group = LogGroup(
            self,
            "AuthenticationLambdaLogGroup",
            log_group_name=f"/avila-labs/{env_slug}/bff-subscriptions-authentication-lambda-log-group",
            retention=RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )
        function_defaults: dict[str, Any] = {
            "runtime": Runtime.PYTHON_3_14,
            "architecture": Architecture.ARM_64,
            "code": Code.from_asset(str(code_path)),
            "memory_size": 512,
            "timeout": Duration.seconds(10),
            "logging_format": LoggingFormat.JSON,
            "log_group": authentication_lambda_log_group,
        }

        authentication_login_function = Function(
            self,
            "AuthenticationLoginFunction",
            function_name=f"bff-subscriptions-authentication-login-function-{env_slug}",
            handler="bff_subscriptions.lambdas.login_function.handler",
            environment={
                "SESSION_KEY_ARN": session_storage.key.key_arn,
                "COGNITO_DOMAIN": cognito_domain,
                "COGNITO_CLIENT_ID": web_client.client.user_pool_client_id,
                "COGNITO_REDIRECT_URI": redirect_uri,
                "COGNITO_LOGOUT_URI": landing_url,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
            },
            **function_defaults,
        )
        session_storage.key.grant(authentication_login_function, "kms:Encrypt")
        http_api.add_routes(
            path="/auth/login",
            methods=[HttpMethod.GET],
            integration=HttpLambdaIntegration("AuthenticationLoginIntegration", authentication_login_function),
        )

        authentication_callback_function = Function(
            self,
            "AuthenticationCallbackFunction",
            function_name=f"bff-subscriptions-authentication-callback-function-{env_slug}",
            handler="bff_subscriptions.lambdas.callback_function.handler",
            environment={
                "SESSIONS_TABLE_NAME": session_storage.table.table_name,
                "SESSION_KEY_ARN": session_storage.key.key_arn,
                "COGNITO_DOMAIN": cognito_domain,
                "COGNITO_ISSUER_URL": cognito_issuer_url,
                "COGNITO_USER_POOL_ID": cognito_user_pool_id,
                "COGNITO_CLIENT_ID": web_client.client.user_pool_client_id,
                "COGNITO_CLIENT_SECRET_ARN": web_client.secret.secret_arn,
                "COGNITO_REDIRECT_URI": redirect_uri,
                "IDENTITIES_TABLE_ARN": identities_table_arn,
                "CREATE_IDENTITY_FUNCTION_ARN": create_identity_function_arn,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
            },
            **function_defaults,
        )
        session_storage.key.grant(authentication_callback_function, "kms:Encrypt", "kms:Decrypt")
        session_storage.table.grant(authentication_callback_function, "dynamodb:PutItem")
        web_client.secret.grant_read(authentication_callback_function)
        authentication_callback_function.add_to_role_policy(PolicyStatement(actions=["dynamodb:GetItem"], resources=[identities_table_arn]))
        authentication_callback_function.add_to_role_policy(
            PolicyStatement(actions=["lambda:InvokeFunction"], resources=[create_identity_function_arn])
        )
        http_api.add_routes(
            path="/auth/callback",
            methods=[HttpMethod.GET],
            integration=HttpLambdaIntegration("AuthenticationCallbackIntegration", authentication_callback_function),
        )

        authentication_session_function = Function(
            self,
            "AuthenticationSessionFunction",
            function_name=f"bff-subscriptions-authentication-session-function-{env_slug}",
            handler="bff_subscriptions.lambdas.session_function.handler",
            environment={
                "SESSIONS_TABLE_NAME": session_storage.table.table_name,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
            },
            **function_defaults,
        )
        session_storage.table.grant(authentication_session_function, "dynamodb:GetItem")
        http_api.add_routes(
            path="/auth/session",
            methods=[HttpMethod.GET],
            integration=HttpLambdaIntegration("AuthenticationSessionIntegration", authentication_session_function),
        )

        authentication_refresh_function = Function(
            self,
            "AuthenticationRefreshFunction",
            function_name=f"bff-subscriptions-authentication-refresh-function-{env_slug}",
            handler="bff_subscriptions.lambdas.refresh_function.handler",
            environment={
                "SESSIONS_TABLE_NAME": session_storage.table.table_name,
                "SESSION_KEY_ARN": session_storage.key.key_arn,
                "COGNITO_DOMAIN": cognito_domain,
                "COGNITO_USER_POOL_ID": cognito_user_pool_id,
                "COGNITO_CLIENT_ID": web_client.client.user_pool_client_id,
                "COGNITO_CLIENT_SECRET_ARN": web_client.secret.secret_arn,
                "COGNITO_REDIRECT_URI": redirect_uri,
                "IDENTITIES_TABLE_ARN": identities_table_arn,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
            },
            **function_defaults,
        )
        session_storage.key.grant(authentication_refresh_function, "kms:Encrypt", "kms:Decrypt")
        session_storage.table.grant(authentication_refresh_function, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem")
        web_client.secret.grant_read(authentication_refresh_function)
        authentication_refresh_function.add_to_role_policy(
            PolicyStatement(actions=["dynamodb:Query"], resources=[f"{identities_table_arn}/index/byIdentityId"])
        )
        http_api.add_routes(
            path="/auth/refresh",
            methods=[HttpMethod.POST],
            integration=HttpLambdaIntegration("AuthenticationRefreshIntegration", authentication_refresh_function),
        )

        authentication_logout_function = Function(
            self,
            "AuthenticationLogoutFunction",
            function_name=f"bff-subscriptions-authentication-logout-function-{env_slug}",
            handler="bff_subscriptions.lambdas.logout_function.handler",
            environment={
                "SESSIONS_TABLE_NAME": session_storage.table.table_name,
                "COGNITO_DOMAIN": cognito_domain,
                "COGNITO_CLIENT_ID": web_client.client.user_pool_client_id,
                "COGNITO_REDIRECT_URI": redirect_uri,
                "COGNITO_LOGOUT_URI": landing_url,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
            },
            **function_defaults,
        )
        session_storage.table.grant(authentication_logout_function, "dynamodb:DeleteItem")
        http_api.add_routes(
            path="/auth/logout",
            methods=[HttpMethod.POST],
            integration=HttpLambdaIntegration("AuthenticationLogoutIntegration", authentication_logout_function),
        )
