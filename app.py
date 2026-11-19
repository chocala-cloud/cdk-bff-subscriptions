from pathlib import Path

from aws_cdk import App, Environment

from infra.config.environments import environments
from infra.stacks.bff_subscriptions_auth_routes_stack import BffSubscriptionsAuthRoutesStack
from infra.stacks.bff_subscriptions_cloudwatch_stack import BffSubscriptionsCloudWatchStack
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from infra.stacks.bff_subscriptions_identity_routes_stack import BffSubscriptionsIdentityRoutesStack
from infra.stacks.bff_subscriptions_person_routes_stack import BffSubscriptionsPersonRoutesStack
from infra.stacks.bff_subscriptions_stack import BffSubscriptionsStack
from infra.stacks.bff_subscriptions_stage_stack import BffSubscriptionsStageStack
from infra.stacks.github_access_stack import GithubAccessStack

LAMBDA_CODE = Path(__file__).resolve().parent / "dist" / "package"


def build_app(code_path: Path = LAMBDA_CODE) -> App:
    app = App()
    for config in environments.values():
        data_stack = BffSubscriptionsDataStack(
            app,
            f"BffSubscriptionsData-{config.env_slug}",
            environment_config=config,
            env=Environment(account=config.account, region=config.region),
            termination_protection=config.termination_protection,
            description=f"BFF Subscriptions Data Stack ({config.env} - BFF Subscriptions)",
        )
        bff_stack = BffSubscriptionsStack(
            app,
            f"BffSubscriptions-{config.env_slug}",
            environment_config=config,
            env=Environment(account=config.account, region=config.region),
            code_path=code_path,
            session_storage=data_stack.session_storage,
            web_client=data_stack.web_client,
            termination_protection=config.termination_protection,
            description=f"BFF Subscriptions Stack ({config.env} - BFF Subscriptions)",
        )
        auth_routes_stack = BffSubscriptionsAuthRoutesStack(
            app,
            f"BffSubscriptionsAuthRoutes-{config.env_slug}",
            environment_config=config,
            env=Environment(account=config.account, region=config.region),
            http_api=bff_stack.http_api,
            authentication_function=bff_stack.authentication_function,
            termination_protection=config.termination_protection,
            description=f"BFF Subscriptions Auth Routes Stack ({config.env} - BFF Subscriptions)",
        )
        identity_routes_stack = BffSubscriptionsIdentityRoutesStack(
            app,
            f"BffSubscriptionsIdentityRoutes-{config.env_slug}",
            environment_config=config,
            env=Environment(account=config.account, region=config.region),
            http_api=bff_stack.http_api,
            session_authorizer=bff_stack.session_authorizer,
            termination_protection=config.termination_protection,
            description=f"BFF Subscriptions Identity Routes Stack ({config.env} - BFF Subscriptions)",
        )
        person_routes_stack = BffSubscriptionsPersonRoutesStack(
            app,
            f"BffSubscriptionsPersonRoutes-{config.env_slug}",
            environment_config=config,
            env=Environment(account=config.account, region=config.region),
            http_api=bff_stack.http_api,
            session_authorizer=bff_stack.session_authorizer,
            termination_protection=config.termination_protection,
            description=f"BFF Subscriptions Person Routes Stack ({config.env} - BFF Subscriptions)",
        )
        stage_stack = BffSubscriptionsStageStack(
            app,
            f"BffSubscriptionsStage-{config.env_slug}",
            environment_config=config,
            env=Environment(account=config.account, region=config.region),
            http_api=bff_stack.http_api,
            route_throttles=auth_routes_stack.route_throttles,
            termination_protection=config.termination_protection,
            description=f"BFF Subscriptions Stage Stack ({config.env} - BFF Subscriptions)",
        )
        stage_stack.add_stack_dependency(auth_routes_stack)
        stage_stack.add_stack_dependency(identity_routes_stack)
        stage_stack.add_stack_dependency(person_routes_stack)
        BffSubscriptionsCloudWatchStack(
            app,
            f"BffSubscriptionsCloudWatch-{config.env_slug}",
            environment_config=config,
            env=Environment(account=config.account, region=config.region),
            functions=bff_stack.functions,
            termination_protection=config.termination_protection,
            description=f"BFF Subscriptions CloudWatch Stack ({config.env} - BFF Subscriptions)",
        )
        # Outside the BffSubscriptions* selector: CI must never deploy the roles it runs as
        GithubAccessStack(
            app,
            f"GithubAccessBffSubscriptions-{config.env_slug}",
            environment_config=config,
            env=Environment(account=config.account, region=config.region),
            termination_protection=config.termination_protection,
            description=f"GitHub access ({config.env} - BFF Subscriptions): Actions deploy and diff roles, deployed locally only",
        )

    return app


if __name__ == "__main__":
    build_app().synth()
