from typing import Any

from aws_cdk import Acknowledgment, Stack, Tags, Validations
from constructs import Construct

from infra.config.environment import EnvironmentConfig


class BffSubscriptionsStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, environment_config: EnvironmentConfig, **kwargs: Any) -> None:
        super().__init__(scope, construct_id, **kwargs)

        Validations.of(self).acknowledge(Acknowledgment(id="CloudFormation-Validate::F0001", reason="Empty until phase 1 adds the HTTP API"))

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
