from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aws_cdk import Duration, RemovalPolicy, Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpApi, HttpAuthorizer, HttpAuthorizerType
from aws_cdk.aws_cloudwatch import Alarm, MathExpression, TreatMissingData
from aws_cdk.aws_cloudwatch_actions import SnsAction
from aws_cdk.aws_iam import PolicyStatement, ServicePrincipal
from aws_cdk.aws_lambda import Architecture, Code, Function, LoggingFormat, Runtime, Tracing
from aws_cdk.aws_logs import LogGroup, RetentionDays
from aws_cdk.aws_sns import Topic
from aws_cdk.aws_ssm import StringParameter
from constructs import Construct

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_data_stack import SessionStorage, WebClient


@dataclass(frozen=True)
class AuthenticationFunctions:
    login: Function
    callback: Function
    session: Function
    refresh: Function
    logout: Function


class BffSubscriptionsStack(Stack):
    http_api: HttpApi
    authentication_functions: AuthenticationFunctions
    session_authorizer: HttpAuthorizer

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

        # BffSubscriptionsStage owns the $default stage: a default stage created here would clash with it
        http_api = HttpApi(self, "HttpApi", api_name=f"bff-subscriptions-{environment_config.env_slug}", create_default_stage=False)

        StringParameter(
            self,
            "ApiUrlParameter",
            parameter_name=f"/avila-labs/{environment_config.env_slug}/cdk-bff-subscriptions/api-url",
            string_value=http_api.api_endpoint,
        )

        self.http_api = http_api
        self.authentication_functions = self._add_authentication(environment_config, code_path, session_storage, web_client)
        self.session_authorizer = self._add_authorization(http_api, environment_config, code_path, session_storage, web_client)
        self._add_alarms(http_api, environment_config)

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")

    def _add_authentication(
        self,
        environment_config: EnvironmentConfig,
        code_path: Path,
        session_storage: SessionStorage,
        web_client: WebClient,
    ) -> AuthenticationFunctions:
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
            # 1769 MB is one full vCPU: less slows the cold start, more pays for a vCPU single-threaded Python never uses
            "memory_size": 1769,
            "timeout": Duration.seconds(10),
            "logging_format": LoggingFormat.JSON,
            "log_group": authentication_lambda_log_group,
            "tracing": Tracing.ACTIVE,
        }

        authentication_login_function = Function(
            self,
            "AuthenticationLoginFunction",
            function_name=f"bff-subscriptions-authentication-login-function-{env_slug}",
            handler="bff_subscriptions.lambdas.login_function.handler",
            environment={
                "LOGIN_STATE_SECRET_ARN": session_storage.login_state_secret.secret_arn,
                "COGNITO_DOMAIN": cognito_domain,
                "COGNITO_CLIENT_ID": web_client.client.user_pool_client_id,
                "COGNITO_REDIRECT_URI": redirect_uri,
                "COGNITO_LOGOUT_URI": landing_url,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
            },
            **function_defaults,
        )
        session_storage.login_state_secret.grant_read(authentication_login_function)

        authentication_callback_function = Function(
            self,
            "AuthenticationCallbackFunction",
            function_name=f"bff-subscriptions-authentication-callback-function-{env_slug}",
            handler="bff_subscriptions.lambdas.callback_function.handler",
            environment={
                "SESSIONS_TABLE_NAME": session_storage.table.table_name,
                "LOGIN_STATE_SECRET_ARN": session_storage.login_state_secret.secret_arn,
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
        session_storage.login_state_secret.grant_read(authentication_callback_function)
        session_storage.key.grant(authentication_callback_function, "kms:Encrypt")
        session_storage.table.grant(authentication_callback_function, "dynamodb:PutItem")
        web_client.secret.grant_read(authentication_callback_function)
        authentication_callback_function.add_to_role_policy(PolicyStatement(actions=["dynamodb:GetItem"], resources=[identities_table_arn]))
        authentication_callback_function.add_to_role_policy(
            PolicyStatement(actions=["lambda:InvokeFunction"], resources=[create_identity_function_arn])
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

        return AuthenticationFunctions(
            login=authentication_login_function,
            callback=authentication_callback_function,
            session=authentication_session_function,
            refresh=authentication_refresh_function,
            logout=authentication_logout_function,
        )

    def _add_authorization(
        self,
        http_api: HttpApi,
        environment_config: EnvironmentConfig,
        code_path: Path,
        session_storage: SessionStorage,
        web_client: WebClient,
    ) -> HttpAuthorizer:
        env_slug = environment_config.env_slug
        cognito_domain = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/domain")
        cognito_user_pool_id = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/user-pool-id")
        app_url = StringParameter.value_for_string_parameter(
            self, f"/avila-labs/{env_slug}/web-subscriptions/chocala-web-subscriptions-{env_slug}/url"
        )
        identities_table_arn = StringParameter.value_for_string_parameter(
            self, f"/avila-labs/{env_slug}/cdk-modulith-core/identity/identities-table-arn"
        )
        redirect_uri = f"{app_url}/api/auth/callback"

        authorization_lambda_log_group = LogGroup(
            self,
            "AuthorizationLambdaLogGroup",
            log_group_name=f"/avila-labs/{env_slug}/bff-subscriptions-authorization-lambda-log-group",
            retention=RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )
        authorization_session_function = Function(
            self,
            "AuthorizationSessionFunction",
            function_name=f"bff-subscriptions-authorization-session-function-{env_slug}",
            handler="bff_subscriptions.lambdas.session_authorizer_function.handler",
            runtime=Runtime.PYTHON_3_14,
            architecture=Architecture.ARM_64,
            code=Code.from_asset(str(code_path)),
            memory_size=1769,
            timeout=Duration.seconds(10),
            logging_format=LoggingFormat.JSON,
            log_group=authorization_lambda_log_group,
            tracing=Tracing.ACTIVE,
            environment={
                "SESSIONS_TABLE_NAME": session_storage.table.table_name,
                "SESSION_KEY_ARN": session_storage.key.key_arn,
                "COGNITO_DOMAIN": cognito_domain,
                "COGNITO_USER_POOL_ID": cognito_user_pool_id,
                "COGNITO_CLIENT_ID": web_client.client.user_pool_client_id,
                "COGNITO_CLIENT_SECRET_ARN": web_client.secret.secret_arn,
                "COGNITO_REDIRECT_URI": redirect_uri,
                "IDENTITIES_TABLE_ARN": identities_table_arn,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authorization",
            },
        )
        session_storage.key.grant(authorization_session_function, "kms:Decrypt")
        session_storage.table.grant(authorization_session_function, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem")
        web_client.secret.grant_read(authorization_session_function)
        authorization_session_function.add_to_role_policy(
            PolicyStatement(actions=["dynamodb:Query"], resources=[f"{identities_table_arn}/index/byIdentityId"])
        )

        session_authorizer = HttpAuthorizer(
            self,
            "SessionAuthorizer",
            http_api=http_api,
            type=HttpAuthorizerType.LAMBDA,
            authorizer_name="session",
            authorizer_uri=f"arn:{self.partition}:apigateway:{self.region}:lambda:path/2015-03-31/functions/{authorization_session_function.function_arn}/invocations",
            identity_source=["$request.header.cookie", "$context.routeKey"],
            enable_simple_responses=True,
            results_cache_ttl=Duration.minutes(5),
        )
        authorization_session_function.add_permission(
            "SessionAuthorizerInvokePermission",
            principal=ServicePrincipal("apigateway.amazonaws.com"),
            source_arn=self.format_arn(
                service="execute-api", resource=http_api.api_id, resource_name=f"authorizers/{session_authorizer.authorizer_id}"
            ),
        )
        return session_authorizer

    def _add_alarms(self, http_api: HttpApi, environment_config: EnvironmentConfig) -> None:
        env_slug = environment_config.env_slug
        alarm_topic = Topic(self, "AlarmTopic", topic_name=f"bff-subscriptions-alarms-{env_slug}")
        functions = [child for child in self.node.children if isinstance(child, Function)]

        api_server_error_alarm = Alarm(
            self,
            "ApiServerErrorAlarm",
            alarm_name=f"bff-subscriptions-api-5xx-{env_slug}",
            metric=http_api.metric_server_error(),
            threshold=1,
            evaluation_periods=1,
            treat_missing_data=TreatMissingData.NOT_BREACHING,
        )
        api_server_error_alarm.add_alarm_action(SnsAction(alarm_topic))

        lambda_error_alarm = Alarm(
            self,
            "LambdaErrorAlarm",
            alarm_name=f"bff-subscriptions-lambda-errors-{env_slug}",
            metric=MathExpression(
                expression="SUM(METRICS())",
                using_metrics={f"errors{index}": function.metric_errors() for index, function in enumerate(functions)},
                label="Errors of every function",
            ),
            threshold=1,
            evaluation_periods=1,
            treat_missing_data=TreatMissingData.NOT_BREACHING,
        )
        lambda_error_alarm.add_alarm_action(SnsAction(alarm_topic))

        lambda_throttle_alarm = Alarm(
            self,
            "LambdaThrottleAlarm",
            alarm_name=f"bff-subscriptions-lambda-throttles-{env_slug}",
            metric=MathExpression(
                expression="SUM(METRICS())",
                using_metrics={f"throttles{index}": function.metric_throttles() for index, function in enumerate(functions)},
                label="Throttles of every function",
            ),
            threshold=1,
            evaluation_periods=1,
            treat_missing_data=TreatMissingData.NOT_BREACHING,
        )
        lambda_throttle_alarm.add_alarm_action(SnsAction(alarm_topic))
