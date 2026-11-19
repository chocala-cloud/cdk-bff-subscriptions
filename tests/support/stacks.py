from dataclasses import dataclass
from pathlib import Path

from aws_cdk import Environment

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_auth_routes_stack import BffSubscriptionsAuthRoutesStack
from infra.stacks.bff_subscriptions_cloudwatch_stack import BffSubscriptionsCloudWatchStack
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from infra.stacks.bff_subscriptions_identity_routes_stack import BffSubscriptionsIdentityRoutesStack
from infra.stacks.bff_subscriptions_person_routes_stack import BffSubscriptionsPersonRoutesStack
from infra.stacks.bff_subscriptions_stack import BffSubscriptionsStack
from infra.stacks.bff_subscriptions_stage_stack import BffSubscriptionsStageStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT


@dataclass(frozen=True)
class BffStacks:
    data: BffSubscriptionsDataStack
    bff: BffSubscriptionsStack
    auth_routes: BffSubscriptionsAuthRoutesStack
    identity_routes: BffSubscriptionsIdentityRoutesStack
    person_routes: BffSubscriptionsPersonRoutesStack
    stage: BffSubscriptionsStageStack
    cloudwatch: BffSubscriptionsCloudWatchStack


def create_stacks(config: EnvironmentConfig, code_path: Path) -> BffStacks:
    app = create_app()
    env = Environment(account=TEST_ACCOUNT, region=config.region)
    data = BffSubscriptionsDataStack(app, f"BffSubscriptionsData-{config.env_slug}", environment_config=config, env=env)
    bff = BffSubscriptionsStack(
        app,
        f"BffSubscriptions-{config.env_slug}",
        environment_config=config,
        env=env,
        code_path=code_path,
        session_storage=data.session_storage,
        web_client=data.web_client,
    )
    auth_routes = BffSubscriptionsAuthRoutesStack(
        app,
        f"BffSubscriptionsAuthRoutes-{config.env_slug}",
        environment_config=config,
        env=env,
        http_api=bff.http_api,
        authentication_function=bff.authentication_function,
    )
    identity_routes = BffSubscriptionsIdentityRoutesStack(
        app,
        f"BffSubscriptionsIdentityRoutes-{config.env_slug}",
        environment_config=config,
        env=env,
        http_api=bff.http_api,
        session_authorizer=bff.session_authorizer,
    )
    person_routes = BffSubscriptionsPersonRoutesStack(
        app,
        f"BffSubscriptionsPersonRoutes-{config.env_slug}",
        environment_config=config,
        env=env,
        http_api=bff.http_api,
        session_authorizer=bff.session_authorizer,
    )
    stage = BffSubscriptionsStageStack(
        app,
        f"BffSubscriptionsStage-{config.env_slug}",
        environment_config=config,
        env=env,
        http_api=bff.http_api,
        route_throttles=auth_routes.route_throttles,
    )
    stage.add_stack_dependency(auth_routes)
    stage.add_stack_dependency(identity_routes)
    stage.add_stack_dependency(person_routes)
    cloudwatch = BffSubscriptionsCloudWatchStack(
        app,
        f"BffSubscriptionsCloudWatch-{config.env_slug}",
        environment_config=config,
        env=env,
        functions=bff.functions,
    )
    return BffStacks(
        data=data,
        bff=bff,
        auth_routes=auth_routes,
        identity_routes=identity_routes,
        person_routes=person_routes,
        stage=stage,
        cloudwatch=cloudwatch,
    )
