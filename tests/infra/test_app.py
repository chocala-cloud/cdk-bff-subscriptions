from pathlib import Path

import pytest
from aws_cdk import Stack

from app import build_app

pytestmark = pytest.mark.infra


def test_app_creates_every_stack_for_every_environment(tmp_path: Path) -> None:
    app = build_app(code_path=tmp_path)
    stacks = [child for child in app.node.children if isinstance(child, Stack)]

    assert sorted((stack.stack_name, stack.account, stack.region, stack.termination_protection) for stack in stacks) == [
        ("BffSubscriptions-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptions-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsAuthRoutes-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsAuthRoutes-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsData-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsData-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsStage-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsStage-production", "792289066708", "eu-west-1", True),
    ]

    app.synth()


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_routes_stack_is_deployed_after_the_bff_stack_and_only_needs_it(tmp_path: Path, env_slug: str) -> None:
    # Cross-stack dependencies only exist once synth resolves the references
    assembly = build_app(code_path=tmp_path).synth()

    dependencies = assembly.get_stack_by_name(f"BffSubscriptionsAuthRoutes-{env_slug}").dependencies

    assert [dependency.id for dependency in dependencies if not dependency.id.endswith(".assets")] == [f"BffSubscriptions-{env_slug}"]


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_stage_stack_is_deployed_after_every_routes_stack(tmp_path: Path, env_slug: str) -> None:
    assembly = build_app(code_path=tmp_path).synth()

    dependencies = assembly.get_stack_by_name(f"BffSubscriptionsStage-{env_slug}").dependencies

    assert sorted(dependency.id for dependency in dependencies if not dependency.id.endswith(".assets")) == [
        f"BffSubscriptions-{env_slug}",
        f"BffSubscriptionsAuthRoutes-{env_slug}",
    ]
