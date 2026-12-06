from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from aws_cdk import ArnFormat, Aws, CfnCondition, Duration, Fn, RemovalPolicy, Stack, Tags, Token
from aws_cdk.aws_apigatewayv2 import CfnRoute, HttpAuthorizer, HttpAuthorizerType, HttpMethod, HttpRoute, HttpRouteKey, IHttpApi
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
_COOKIE_SOURCE = "$request.header.cookie"
_ORIGIN_VERIFY_SOURCE = "$request.header.x-amzn-waf-origin-verify"


@dataclass(frozen=True)
class OriginVerify:
    mode: str
    secret_name: str
    secret_arn: str
    enforced: CfnCondition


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

        origin_verify = self._add_origin_verify(environment_config)
        self.authentication_function = self._add_authentication(
            environment_config, code_path, session_storage, web_client, identities_table=identities_table
        )
        self.session_authorizer = self._add_authorization(
            http_api, environment_config, code_path, session_storage, web_client, origin_verify=origin_verify, identities_table=identities_table
        )
        origin_authorizer = self._add_origin_authorization(http_api, environment_config, code_path, origin_verify)
        self._add_authentication_routes(http_api, self.authentication_function, self.session_authorizer, origin_authorizer, origin_verify.enforced)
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

    def _add_origin_verify(self, environment_config: EnvironmentConfig) -> OriginVerify:
        env_slug = environment_config.env_slug
        mode = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/waf/origin-verify-mode")
        secret_name = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/waf/origin-verify-secret-name")

        enforced = CfnCondition(self, "OriginVerifyEnforced", expression=Fn.condition_equals(mode, "enforce"))
        # Secrets Manager appends six random characters to the ARN: without them the policy matches no secret
        secret_arn = self.format_arn(
            service="secretsmanager", resource="secret", resource_name=f"{secret_name}-??????", arn_format=ArnFormat.COLON_RESOURCE_NAME
        )
        return OriginVerify(mode=mode, secret_name=secret_name, secret_arn=secret_arn, enforced=enforced)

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
                "COGNITO_EXTRA_REDIRECT_URIS": ",".join(environment_config.extra_callback_urls),
                "COGNITO_EXTRA_LOGOUT_URIS": ",".join(environment_config.extra_logout_urls),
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

    def _add_authentication_routes(
        self,
        http_api: IHttpApi,
        authentication_function: Function,
        session_authorizer: HttpAuthorizer,
        origin_authorizer: HttpAuthorizer,
        origin_verify_enforced: CfnCondition,
    ) -> None:
        # The integration takes the logical ID of the first route bound to it: keep the login route first
        authentication_integration = HttpLambdaIntegration("AuthenticationIntegration", authentication_function)

        login_route = WebApiRoute(
            self,
            "AuthenticationLoginRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/login", HttpMethod.GET),
            integration=authentication_integration,
        )
        callback_route = WebApiRoute(
            self,
            "AuthenticationCallbackRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/callback", HttpMethod.GET),
            integration=authentication_integration,
        )
        session_route = WebApiRoute(
            self,
            "AuthenticationSessionRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/session", HttpMethod.GET),
            integration=authentication_integration,
        )
        refresh_route = WebApiRoute(
            self,
            "AuthenticationRefreshRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/refresh", HttpMethod.POST),
            integration=authentication_integration,
        )
        logout_route = WebApiRoute(
            self,
            "AuthenticationLogoutRoute",
            http_api=http_api,
            route_key=HttpRouteKey.with_("/auth/logout", HttpMethod.POST),
            integration=authentication_integration,
        )
        _attach_origin_authorizer_when_enforced(login_route, origin_authorizer, origin_verify_enforced)
        _attach_origin_authorizer_when_enforced(callback_route, origin_authorizer, origin_verify_enforced)
        _attach_origin_authorizer_when_enforced(session_route, origin_authorizer, origin_verify_enforced)
        _attach_origin_authorizer_when_enforced(refresh_route, origin_authorizer, origin_verify_enforced)
        _attach_origin_authorizer_when_enforced(logout_route, origin_authorizer, origin_verify_enforced)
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
        origin_verify: OriginVerify,
        identities_table: TableV2,
    ) -> HttpAuthorizer:
        env_slug = environment_config.env_slug
        cognito_domain = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/domain")
        cognito_issuer_url = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/issuer-url")
        cognito_user_pool_id = StringParameter.value_for_string_parameter(self, f"/avila-labs/{env_slug}/cdk-platform-infra/cognito/user-pool-id")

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
                "IDENTITIES_TABLE_ARN": identities_table.table_arn,
                "ORIGIN_VERIFY_MODE": origin_verify.mode,
                "ORIGIN_VERIFY_SECRET_NAME": origin_verify.secret_name,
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
        authorization_session_function.add_to_role_policy(
            PolicyStatement(actions=["secretsmanager:GetSecretValue"], resources=[origin_verify.secret_arn])
        )

        session_authorizer = HttpAuthorizer(
            self,
            "SessionAuthorizer",
            http_api=http_api,
            type=HttpAuthorizerType.LAMBDA,
            authorizer_name="session",
            authorizer_uri=f"arn:{self.partition}:apigateway:{self.region}:lambda:path/2015-03-31/functions/{authorization_session_function.function_arn}/invocations",
            # Under enforce the header joins the cache key: without it a cookie that once passed Amplify skips the check for 5 minutes
            identity_source=Token.as_list(
                Fn.condition_if(origin_verify.enforced.logical_id, [_COOKIE_SOURCE, _ORIGIN_VERIFY_SOURCE], [_COOKIE_SOURCE])
            ),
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

    def _add_origin_authorization(
        self, http_api: IHttpApi, environment_config: EnvironmentConfig, code_path: Path, origin_verify: OriginVerify
    ) -> HttpAuthorizer:
        env_slug = environment_config.env_slug

        authorization_origin_lambda_log_group = LogGroup(
            self,
            "AuthorizationOriginLambdaLogGroup",
            log_group_name=f"/avila-labs/{env_slug}/bff-subscriptions-authorization-origin-lambda-log-group",
            retention=RetentionDays.ONE_MONTH,
            removal_policy=RemovalPolicy.DESTROY,
        )
        authorization_origin_function = Function(
            self,
            "AuthorizationOriginFunction",
            function_name=f"bff-subscriptions-authorization-origin-function-{env_slug}",
            handler="bff_subscriptions.web.lambdas.origin_authorizer_function.handler",
            runtime=Runtime.PYTHON_3_14,
            architecture=Architecture.ARM_64,
            code=Code.from_asset(str(code_path)),
            memory_size=1769,
            timeout=Duration.seconds(10),
            logging_format=LoggingFormat.JSON,
            log_group=authorization_origin_lambda_log_group,
            tracing=Tracing.ACTIVE,
            environment={
                "ORIGIN_VERIFY_MODE": origin_verify.mode,
                "ORIGIN_VERIFY_SECRET_NAME": origin_verify.secret_name,
                "POWERTOOLS_SERVICE_NAME": "bff-subscriptions-authorization",
            },
        )
        authorization_origin_function.add_to_role_policy(
            PolicyStatement(actions=["secretsmanager:GetSecretValue"], resources=[origin_verify.secret_arn])
        )

        origin_authorizer = HttpAuthorizer(
            self,
            "OriginAuthorizer",
            http_api=http_api,
            type=HttpAuthorizerType.LAMBDA,
            authorizer_name="origin",
            authorizer_uri=f"arn:{self.partition}:apigateway:{self.region}:lambda:path/2015-03-31/functions/{authorization_origin_function.function_arn}/invocations",
            identity_source=[_ORIGIN_VERIFY_SOURCE],
            enable_simple_responses=True,
            results_cache_ttl=Duration.minutes(5),
        )
        authorization_origin_function.add_permission(
            "OriginAuthorizerInvokePermission",
            principal=ServicePrincipal("apigateway.amazonaws.com"),
            source_arn=self.format_arn(
                service="execute-api", resource=http_api.api_id, resource_name=f"authorizers/{origin_authorizer.authorizer_id}"
            ),
        )
        return origin_authorizer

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


def _attach_origin_authorizer_when_enforced(route: HttpRoute, origin_authorizer: HttpAuthorizer, enforced: CfnCondition) -> None:
    # HttpRoute only binds a fixed authorizer: a conditional one has to go on the CloudFormation properties
    cfn_route = cast(CfnRoute, route.node.default_child)
    cfn_route.add_property_override("AuthorizationType", Fn.condition_if(enforced.logical_id, "CUSTOM", "NONE"))
    cfn_route.add_property_override("AuthorizerId", Fn.condition_if(enforced.logical_id, origin_authorizer.authorizer_id, Aws.NO_VALUE))
