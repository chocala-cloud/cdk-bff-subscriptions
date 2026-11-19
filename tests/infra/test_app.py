from fnmatch import fnmatch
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
        ("BffSubscriptionsCloudWatch-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsCloudWatch-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsData-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsData-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsIdentityRoutes-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsIdentityRoutes-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsPersonRoutes-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsPersonRoutes-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsStage-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsStage-production", "792289066708", "eu-west-1", True),
        ("GithubAccessBffSubscriptions-development", "068889454979", "eu-west-1", False),
        ("GithubAccessBffSubscriptions-production", "792289066708", "eu-west-1", True),
    ]

    app.synth()


@pytest.mark.parametrize("routes", ["Auth", "Identity", "Person"])
@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_routes_stack_is_deployed_after_the_bff_stack_and_only_needs_it(tmp_path: Path, env_slug: str, routes: str) -> None:
    # Cross-stack dependencies only exist once synth resolves the references
    assembly = build_app(code_path=tmp_path).synth()

    dependencies = assembly.get_stack_by_name(f"BffSubscriptions{routes}Routes-{env_slug}").dependencies

    assert [dependency.id for dependency in dependencies if not dependency.id.endswith(".assets")] == [f"BffSubscriptions-{env_slug}"]


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_cloudwatch_stack_is_deployed_after_the_bff_stack_and_only_needs_it(tmp_path: Path, env_slug: str) -> None:
    assembly = build_app(code_path=tmp_path).synth()

    dependencies = assembly.get_stack_by_name(f"BffSubscriptionsCloudWatch-{env_slug}").dependencies

    assert [dependency.id for dependency in dependencies if not dependency.id.endswith(".assets")] == [f"BffSubscriptions-{env_slug}"]


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_stage_stack_is_deployed_after_every_routes_stack(tmp_path: Path, env_slug: str) -> None:
    assembly = build_app(code_path=tmp_path).synth()

    dependencies = assembly.get_stack_by_name(f"BffSubscriptionsStage-{env_slug}").dependencies

    assert sorted(dependency.id for dependency in dependencies if not dependency.id.endswith(".assets")) == [
        f"BffSubscriptions-{env_slug}",
        f"BffSubscriptionsAuthRoutes-{env_slug}",
        f"BffSubscriptionsIdentityRoutes-{env_slug}",
        f"BffSubscriptionsPersonRoutes-{env_slug}",
    ]


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_deploy_selection_never_includes_the_access_stack(tmp_path: Path, env_slug: str) -> None:
    names = [child.stack_name for child in build_app(code_path=tmp_path).node.children if isinstance(child, Stack)]

    selected = sorted(name for name in names if fnmatch(name, f"BffSubscriptions*-{env_slug}"))

    assert selected == [
        f"BffSubscriptions-{env_slug}",
        f"BffSubscriptionsAuthRoutes-{env_slug}",
        f"BffSubscriptionsCloudWatch-{env_slug}",
        f"BffSubscriptionsData-{env_slug}",
        f"BffSubscriptionsIdentityRoutes-{env_slug}",
        f"BffSubscriptionsPersonRoutes-{env_slug}",
        f"BffSubscriptionsStage-{env_slug}",
    ]
