from dataclasses import dataclass
from typing import Any

from aws_cdk import RemovalPolicy, Stack, Tags
from aws_cdk.aws_dynamodb import Attribute, AttributeType, Billing, TableV2
from aws_cdk.aws_kms import Key
from constructs import Construct

from infra.config.environment import EnvironmentConfig


@dataclass(frozen=True)
class SessionStorage:
    table: TableV2
    key: Key


class BffSubscriptionsDataStack(Stack):
    session_storage: SessionStorage

    def __init__(self, scope: Construct, construct_id: str, *, environment_config: EnvironmentConfig, **kwargs: Any) -> None:
        super().__init__(scope, construct_id, **kwargs)

        session_key = Key(
            self,
            "SessionKey",
            alias=f"avila-labs/{environment_config.env_slug}/cdk-bff-subscriptions/session-key",
            description="Seals the BFF login cookie and encrypts refresh tokens in sessions",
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
        self.session_storage = SessionStorage(table=sessions_table, key=session_key)

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
