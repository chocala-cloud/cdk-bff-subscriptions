from pathlib import Path
from typing import Any

from aws_cdk import Duration, RemovalPolicy, Stack, Tags
from aws_cdk.aws_apigatewayv2 import HttpAuthorizer, HttpAuthorizerType, HttpMethod, HttpRouteKey, IHttpApi
from aws_cdk.aws_apigatewayv2_integrations import HttpLambdaIntegration
from aws_cdk.aws_cloudwatch import Alarm, MathExpression, TreatMissingData
from aws_cdk.aws_cloudwatch_actions import SnsAction
from aws_cdk.aws_dynamodb import TableV2
from aws_cdk.aws_iam import PolicyStatement, ServicePrincipal
from aws_cdk.aws_lambda import Architecture, Code, Function, LoggingFormat, Runtime, Tracing
from aws_cdk.aws_logs import LogGroup, RetentionDays
from aws_cdk.aws_sns import Topic
from aws_cdk.aws_ssm import StringParameter
from constructs import Construct

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_data_stack import SessionStorage, WebClient
from infra.stacks.bff_subscriptions_stage_stack import RouteThrottle
from infra.web_api_route import WebApiRoute

_APP_SUBDOMAIN = "app"


class BffSubscriptionsAuthStack(Stack):
    authentication_function: Function
    session_authorizer: HttpAuthorizer
    functions: tuple[Function, ...]
    route_throttles: tuple[RouteThrottle, ...]

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        environment_config: EnvironmentConfig,
        code_path: Path,
        http_api: IHttpApi,
        session_storage: SessionStorage,
        identities_table: TableV2,
        web_client: WebClient,
        **kwargs: Any,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)

        self.authentication_function = self._add_authentication(
            environment_config, code_path, session_storage, web_client, identities_table=identities_table
        )
        self.session_authorizer = self._add_authorization(
            http_api, environment_config, code_path, session_storage, web_client, identities_table=identities_table
        )
        self._add_authentication_routes(http_api, self.authentication_function, self.session_authorizer)
        self.route_throttles = (
            RouteThrottle(route_key="GET /auth/login", rate_limit=20, burst_limit=40),
            RouteThrottle(route_key="GET /auth/callback", rate_limit=20, burst_limit=40),
            RouteThrottle(route_key="GET /auth/session", rate_limit=20, burst_limit=40),
            RouteThrottle(route_key="POST /auth/refresh", rate_limit=20, burst_limit=40),
            RouteThrottle(route_key="POST /auth/logout", rate_limit=20, burst_limit=40),
        )
        self._add_alarms(http_api, environment_config)
        self.functions = tuple(child for child in self.node.children if isinstance(child, Function))

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")

    def _add_authentication(
        self,
        environment_config: EnvironmentConfig,
        code_path: Path,
        session_storage: SessionStorage,
        web_client: WebClient,
        *,
        identities_table: TableV2,
    ) -> Function:
        env_slug = environment_config.env_slug
        cognito_domain = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/domain")
        cognito_issuer_url = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/issuer-url")
        cognito_user_pool_id = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/user-pool-id")
        zone_name = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/dns/zone-name")
        landing_url = f"https://{zone_name}"
        redirect_uri = f"https://{_APP_SUBDOMAIN}.{zone_name}/api/auth/callback"

        authentication_lambda_log_group = LogGroup(
            self,
            "AuthenticationLambdaLogGroup",
            log_group_name=f"/avila-labs/{env_slug}/bff-subscriptions-authentication-lambda-log-group",
            retention=RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )
        authentication_function = Function(
            self,
            "AuthenticationFunction",
            function_name=f"bff-subscriptions-authentication-function-{env_slug}",
            handler="bff_subscriptions.web.lambdas.auth_function.handler",
            runtime=Runtime.PYTHON_3_14,
            architecture=Architecture.ARM_64,
            code=Code.from_asset(str(code_path)),
            # 1769 MB is one full vCPU: less slows the cold start, more pays for a vCPU single-threaded Python never uses
            memory_size=1769,
            timeout=Duration.seconds(10),
            logging_format=LoggingFormat.JSON,
            log_group=authentication_lambda_log_group,
            tracing=Tracing.ACTIVE,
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
                "COGNITO_LOGOUT_URI": landing_url,
                "IDENTITIES_TABLE_ARN": identities_table.table_arn,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authentication",
            },
        )
        session_storage.login_state_secret.grant_read(authentication_function)
        session_storage.key.grant(authentication_function, "kms:Encrypt", "kms:Decrypt")
        session_storage.table.grant(authentication_function, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem")
        web_client.secret.grant_read(authentication_function)
        # Not identities_table.grant(): it adds the index/* wildcard, and the function only queries byIdentityId
        authentication_function.add_to_role_policy(
            PolicyStatement(actions=["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem"], resources=[identities_table.table_arn])
        )
        authentication_function.add_to_role_policy(
            PolicyStatement(actions=["dynamodb:Query"], resources=[f"{identities_table.table_arn}/index/byIdentityId"])
        )

        return authentication_function

    def _add_authentication_routes(self, http_api: IHttpApi, authentication_function: Function, session_authorizer: HttpAuthorizer) -> None:
        # The integration takes the logical ID of the first route bound to it: keep the login route first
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
        session_route_authorizer = HttpAuthorizer.from_http_authorizer_attributes(
            self, "SessionRouteAuthorizer", authorizer_id=session_authorizer.authorizer_id, authorizer_type="CUSTOM"
        )
        WebApiRoute(
            self,
            "AuthenticationIdentityRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/v1/identities/me", HttpMethod.GET),
            integration=authentication_integration,
            authorizer=session_route_authorizer,
        )

    def _add_authorization(
        self,
        http_api: IHttpApi,
        environment_config: EnvironmentConfig,
        code_path: Path,
        session_storage: SessionStorage,
        web_client: WebClient,
        *,
        identities_table: TableV2,
    ) -> HttpAuthorizer:
        env_slug = environment_config.env_slug
        cognito_domain = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/domain")
        cognito_issuer_url = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/issuer-url")
        cognito_user_pool_id = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/user-pool-id")
        zone_name = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/dns/zone-name")
        redirect_uri = f"https://{_APP_SUBDOMAIN}.{zone_name}/api/auth/callback"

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
            handler="bff_subscriptions.web.lambdas.session_authorizer_function.handler",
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
                "COGNITO_ISSUER_URL": cognito_issuer_url,
                "COGNITO_USER_POOL_ID": cognito_user_pool_id,
                "COGNITO_CLIENT_ID": web_client.client.user_pool_client_id,
                "COGNITO_CLIENT_SECRET_ARN": web_client.secret.secret_arn,
                "COGNITO_REDIRECT_URI": redirect_uri,
                "IDENTITIES_TABLE_ARN": identities_table.table_arn,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authorization",
            },
        )
        session_storage.key.grant(authorization_session_function, "kms:Decrypt")
        session_storage.table.grant(authorization_session_function, "dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:DeleteItem")
        web_client.secret.grant_read(authorization_session_function)
        authorization_session_function.add_to_role_policy(PolicyStatement(actions=["dynamodb:UpdateItem"], resources=[identities_table.table_arn]))
        authorization_session_function.add_to_role_policy(
            PolicyStatement(actions=["dynamodb:Query"], resources=[f"{identities_table.table_arn}/index/byIdentityId"])
        )

        session_authorizer = HttpAuthorizer(
            self,
            "SessionAuthorizer",
            http_api=http_api,
            type=HttpAuthorizerType.LAMBDA,
            authorizer_name="session",
            authorizer_uri=f"arn:{self.partition}:apigateway:{self.region}:lambda:path/2015-03-31/functions/{authorization_session_function.function_arn}/invocations",
            identity_source=["$request.header.cookie"],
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
        StringParameter(
            self,
            "SessionAuthorizerIdParameter",
            parameter_name=f"/avila-labs/{env_slug}/cdk-bff-subscriptions/web-api/session-authorizer-id",
            string_value=session_authorizer.authorizer_id,
        )
        return session_authorizer

    def _add_alarms(self, http_api: IHttpApi, environment_config: EnvironmentConfig) -> None:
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
