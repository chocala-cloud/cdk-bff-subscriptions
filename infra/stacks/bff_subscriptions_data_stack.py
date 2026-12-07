import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aws_cdk import Duration, RemovalPolicy, Stack, Tags
from aws_cdk.aws_cognito import (
    AuthFlow,
    CfnManagedLoginBranding,
    OAuthFlows,
    OAuthScope,
    OAuthSettings,
    UserPool,
    UserPoolClient,
    UserPoolClientIdentityProvider,
)
from aws_cdk.aws_dynamodb import (
    Attribute,
    AttributeType,
    Billing,
    GlobalSecondaryIndexPropsV2,
    PointInTimeRecoverySpecification,
    ProjectionType,
    TableV2,
)
from aws_cdk.aws_kms import Key
from aws_cdk.aws_secretsmanager import Secret, SecretStringGenerator
from aws_cdk.aws_ssm import StringParameter
from constructs import Construct

from infra.config.environment import EnvironmentConfig

_MANAGED_LOGIN_SETTINGS = Path(__file__).with_name("managed_login_settings.json")
_APP_SUBDOMAIN = "app"


@dataclass(frozen=True)
class SessionStorage:
    table: TableV2
    key: Key
    login_state_secret: Secret


@dataclass(frozen=True)
class WebClient:
    client: UserPoolClient
    secret: Secret


class BffSubscriptionsDataStack(Stack):
    session_storage: SessionStorage
    identities_table: TableV2
    web_client: WebClient

    def __init__(self, scope: Construct, construct_id: str, *, environment_config: EnvironmentConfig, **kwargs: Any) -> None:
        super().__init__(scope, construct_id, **kwargs)

        session_key = Key(
            self,
            "SessionKey",
            alias=f"avila-labs/{environment_config.env_slug}/cdk-bff-subscriptions/session-key",
            description="Encrypts refresh tokens in sessions",
            enable_key_rotation=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        sessions_table = TableV2(
            self,
            "SessionsTable",
            partition_key=Attribute(name="sessionId", type=AttributeType.STRING),
            billing=Billing.on_demand(),
            time_to_live_attribute="ttl",
            deletion_protection=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        login_state_secret = Secret(
            self,
            "LoginStateSecret",
            secret_name=f"avila-labs/{environment_config.env_slug}/cdk-bff-subscriptions/login-state-secret",
            description="Seals the BFF login cookie",
            generate_secret_string=SecretStringGenerator(password_length=64, exclude_punctuation=True),
            removal_policy=RemovalPolicy.DESTROY,
        )
        self.session_storage = SessionStorage(table=sessions_table, key=session_key, login_state_secret=login_state_secret)

        self.identities_table = TableV2(
            self,
            "IdentitiesTable",
            partition_key=Attribute(name="providerSubject", type=AttributeType.STRING),
            global_secondary_indexes=[
                GlobalSecondaryIndexPropsV2(
                    index_name="byIdentityId",
                    partition_key=Attribute(name="identityId", type=AttributeType.STRING),
                    projection_type=ProjectionType.ALL,
                )
            ],
            billing=Billing.on_demand(),
            deletion_protection=True,
            point_in_time_recovery_specification=PointInTimeRecoverySpecification(point_in_time_recovery_enabled=True),
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.web_client = self._create_web_client(environment_config)

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")

    def _create_web_client(self, environment_config: EnvironmentConfig) -> WebClient:
        slug = environment_config.env_slug
        user_pool_id = StringParameter.value_for_string_parameter(self, f"/avila-labs/{slug}/cdk-platform-infra/cognito/user-pool-id")
        zone_name = StringParameter.value_for_string_parameter(self, f"/avila-labs/{slug}/cdk-platform-infra/dns/zone-name")
        app_url = f"https://{_APP_SUBDOMAIN}.{zone_name}"
        landing_url = f"https://{zone_name}"
        user_pool = UserPool.from_user_pool_id(self, "ChocalaWebUserPool", user_pool_id=user_pool_id)
        user_pool_client = UserPoolClient(
            self,
            "BffSubscriptionsUserPoolClient",
            user_pool=user_pool,
            generate_secret=True,
            auth_flows=AuthFlow(user_password=False, user_srp=False, custom=False, admin_user_password=False),
            o_auth=OAuthSettings(
                flows=OAuthFlows(authorization_code_grant=True),
                scopes=[OAuthScope.OPENID, OAuthScope.EMAIL],
                callback_urls=[f"{app_url}/api/auth/callback", *environment_config.extra_callback_urls],
                logout_urls=[landing_url, *environment_config.extra_logout_urls],
            ),
            supported_identity_providers=[UserPoolClientIdentityProvider.COGNITO],
            prevent_user_existence_errors=True,
            enable_token_revocation=True,
            refresh_token_validity=Duration.days(30),
            access_token_validity=Duration.hours(1),
            id_token_validity=Duration.hours(1),
        )
        user_pool_client.apply_removal_policy(RemovalPolicy.RETAIN)
        CfnManagedLoginBranding(
            self,
            "BffSubscriptionsManagedLoginBranding",
            user_pool_id=user_pool_id,
            client_id=user_pool_client.user_pool_client_id,
            settings=json.loads(_MANAGED_LOGIN_SETTINGS.read_text()),
        )
        client_secret = Secret(
            self,
            "BffSubscriptionsCognitoClientSecret",
            secret_name=f"avila-labs/{slug}/cdk-bff-subscriptions/cognito/client-secret",
            secret_string_value=user_pool_client.user_pool_client_secret,
            removal_policy=RemovalPolicy.DESTROY,
        )
        return WebClient(client=user_pool_client, secret=client_secret)
