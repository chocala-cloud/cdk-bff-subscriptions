import pytest
from aws_cdk import Environment
from aws_cdk.cx_api import CloudFormationStackArtifact

from infra.config.environment import EnvironmentConfig
from infra.stacks.bff_subscriptions_data_stack import BffSubscriptionsDataStack
from tests.support.cdk_app import create_app
from tests.support.factory.config import TEST_ACCOUNT, create_config

pytestmark = pytest.mark.infra


def _synth(config: EnvironmentConfig) -> CloudFormationStackArtifact:
    app = create_app()
    stack = BffSubscriptionsDataStack(
        app,
        f"BffSubscriptionsData-{config.env_slug}",
        environment_config=config,
        env=Environment(account=TEST_ACCOUNT, region=config.region),
    )
    return app.synth().get_stack_artifact(stack.artifact_id)


@pytest.fixture
def dev() -> CloudFormationStackArtifact:
    return _synth(create_config())


def test_logical_ids_never_change(dev: CloudFormationStackArtifact) -> None:
    # Renaming a construct ID makes CloudFormation replace the resource
    assert set(dev.template.get("Resources", {})) == set()
