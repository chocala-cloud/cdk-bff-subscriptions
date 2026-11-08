from typing import Any

from aws_cdk import CfnOutput, Duration, Stack, Tags
from aws_cdk.aws_iam import OidcProviderNative, OpenIdConnectPrincipal, PolicyDocument, PolicyStatement, Role
from constructs import Construct

from infra.config.environment import EnvironmentConfig


class GithubAccessStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, environment_config: EnvironmentConfig, **kwargs: Any) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # Created by hand in each account: declaring it here would fail as a duplicate
        github_provider = OidcProviderNative.from_oidc_provider_arn(
            self,
            "GithubOidcProvider",
            f"arn:aws:iam::{self.account}:oidc-provider/token.actions.githubusercontent.com",
        )

        deploy_role = Role(
            self,
            "DeployRole",
            role_name="github-deploy-cdk-bff-subscriptions",
            assumed_by=OpenIdConnectPrincipal(
                github_provider,
                conditions={
                    "StringEquals": {
                        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
                        "token.actions.githubusercontent.com:sub": (
                            f"repo:avila-labs-dev/cdk-bff-subscriptions:environment:{environment_config.env_slug}"
                        ),
                    }
                },
            ),
            max_session_duration=Duration.hours(1),
            inline_policies={
                "AssumeCdkBootstrapRoles": PolicyDocument(
                    statements=[PolicyStatement(actions=["sts:AssumeRole"], resources=[f"arn:aws:iam::{self.account}:role/cdk-hnb659fds-*"])]
                )
            },
        )

        CfnOutput(self, "DeployRoleArn", value=deploy_role.role_arn)

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
