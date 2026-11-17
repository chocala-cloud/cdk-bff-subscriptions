from typing import Any

from aws_cdk import Stack, Tags
from aws_cdk.aws_iam import OidcProviderNative, OpenIdConnectPrincipal, PolicyDocument, PolicyStatement, Role
from constructs import Construct

from infra.config.environment import EnvironmentConfig


class GithubAccessStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, environment_config: EnvironmentConfig, **kwargs: Any) -> None:
        super().__init__(scope, construct_id, **kwargs)
        github = environment_config.github

        # The organisation puts immutable IDs in the subject: the plain
        # repo:avila-labs-dev/cdk-bff-subscriptions form never matches a token
        subject_prefix = "repo:avila-labs-dev@328672814/cdk-bff-subscriptions@1423753169"
        bootstrap_role_prefix = f"arn:aws:iam::{self.account}:role/cdk-hnb659fds"
        bff_stacks_arn = f"arn:aws:cloudformation:*:{self.account}:stack/BffSubscriptions*-{environment_config.env_slug}/*"

        # Created by hand in each account: declaring it here would fail as a duplicate
        github_provider = OidcProviderNative.from_oidc_provider_arn(
            self,
            "GithubOidcProvider",
            f"arn:aws:iam::{self.account}:oidc-provider/token.actions.githubusercontent.com",
        )

        deploy_claims = {"token.actions.githubusercontent.com:aud": "sts.amazonaws.com"}
        if github.deploy_actor_id is not None:
            deploy_claims["token.actions.githubusercontent.com:actor_id"] = github.deploy_actor_id

        Role(
            self,
            "DeployRole",
            role_name="github-deploy-cdk-bff-subscriptions",
            assumed_by=OpenIdConnectPrincipal(
                github_provider,
                conditions={
                    "StringEquals": deploy_claims,
                    "StringLike": {"token.actions.githubusercontent.com:sub": f"{subject_prefix}:ref:{github.deploy_ref}"},
                },
            ),
            inline_policies={
                "AssumeCdkBootstrapRoles": PolicyDocument(
                    statements=[
                        PolicyStatement(
                            actions=["sts:AssumeRole"],
                            resources=[
                                f"{bootstrap_role_prefix}-deploy-role-*",
                                f"{bootstrap_role_prefix}-file-publishing-role-*",
                                f"{bootstrap_role_prefix}-lookup-role-*",
                            ],
                        )
                    ]
                )
            },
        )

        Role(
            self,
            "DiffRole",
            role_name="github-diff-cdk-bff-subscriptions",
            assumed_by=OpenIdConnectPrincipal(
                github_provider,
                conditions={
                    "StringEquals": {
                        "token.actions.githubusercontent.com:aud": "sts.amazonaws.com",
                        "token.actions.githubusercontent.com:sub": f"{subject_prefix}:pull_request",
                    },
                },
            ),
            inline_policies={
                "ReadBffStacks": PolicyDocument(
                    statements=[
                        PolicyStatement(
                            actions=["cloudformation:DescribeStacks", "cloudformation:GetTemplate"],
                            resources=[bff_stacks_arn],
                        )
                    ]
                )
            },
        )

        Tags.of(self).add("Project", "cdk-bff-subscriptions")
        Tags.of(self).add("Environment", environment_config.env)
        Tags.of(self).add("ManagedBy", "cdk")
