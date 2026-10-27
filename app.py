from pathlib import Path

from aws_cdk import App, Environment

from infra.config.environments import environments
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from infra.stacks.bff_subscriptions_stack import BffSubscriptionsStack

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
        BffSubscriptionsStack(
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

    return app


if __name__ == "__main__":
    build_app().synth()
