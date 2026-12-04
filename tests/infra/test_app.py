from fnmatch import fnmatch
from pathlib import Path

import pytest
from aws_cdk import App, Stack
from aws_cdk.assertions import Template

from app import build_app

pytestmark = pytest.mark.infra


def _get_route_authorizations(app: App, env_slug: str) -> list[tuple[str, str]]:
    stacks = [child for child in app.node.children if isinstance(child, Stack) and child.stack_name.endswith(f"-{env_slug}")]
    authorizations: list[tuple[str, str]] = []
    for stack in stacks:
        routes = Template.from_stack(stack).find_resources("AWS::ApiGatewayV2::Route").values()
        authorizations.extend((route["Properties"]["RouteKey"], route["Properties"]["AuthorizationType"]) for route in routes)
    return sorted(authorizations)


def test_app_creates_every_stack_for_every_environment(tmp_path: Path) -> None:
    app = build_app(code_path=tmp_path)
    stacks = [child for child in app.node.children if isinstance(child, Stack)]

    assert sorted((stack.stack_name, stack.account, stack.region, stack.termination_protection) for stack in stacks) == [
        ("BffSubscriptions-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptions-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsAuth-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsAuth-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsCloudWatch-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsCloudWatch-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsData-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsData-production", "792289066708", "eu-west-1", True),
        ("BffSubscriptionsStage-development", "068889454979", "eu-west-1", False),
        ("BffSubscriptionsStage-production", "792289066708", "eu-west-1", True),
        ("GithubAccessBffSubscriptions-development", "068889454979", "eu-west-1", False),
        ("GithubAccessBffSubscriptions-production", "792289066708", "eu-west-1", True),
    ]

    app.synth()


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_auth_stack_is_deployed_after_the_api_and_the_data_stacks(tmp_path: Path, env_slug: str) -> None:
    # Cross-stack dependencies only exist once synth resolves the references
    assembly = build_app(code_path=tmp_path).synth()

    dependencies = assembly.get_stack_by_name(f"BffSubscriptionsAuth-{env_slug}").dependencies

    assert sorted(dependency.id for dependency in dependencies if not dependency.id.endswith(".assets")) == [
        f"BffSubscriptions-{env_slug}",
        f"BffSubscriptionsData-{env_slug}",
    ]


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_cloudwatch_stack_is_deployed_after_the_auth_stack_and_only_needs_it(tmp_path: Path, env_slug: str) -> None:
    assembly = build_app(code_path=tmp_path).synth()

    dependencies = assembly.get_stack_by_name(f"BffSubscriptionsCloudWatch-{env_slug}").dependencies

    assert [dependency.id for dependency in dependencies if not dependency.id.endswith(".assets")] == [f"BffSubscriptionsAuth-{env_slug}"]


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_stage_stack_is_deployed_after_every_stack_with_routes(tmp_path: Path, env_slug: str) -> None:
    assembly = build_app(code_path=tmp_path).synth()

    dependencies = assembly.get_stack_by_name(f"BffSubscriptionsStage-{env_slug}").dependencies

    assert sorted(dependency.id for dependency in dependencies if not dependency.id.endswith(".assets")) == [
        f"BffSubscriptions-{env_slug}",
        f"BffSubscriptionsAuth-{env_slug}",
    ]


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_deploy_selection_never_includes_the_access_stack(tmp_path: Path, env_slug: str) -> None:
    names = [child.stack_name for child in build_app(code_path=tmp_path).node.children if isinstance(child, Stack)]

    selected = sorted(name for name in names if fnmatch(name, f"BffSubscriptions*-{env_slug}"))

    assert selected == [
        f"BffSubscriptions-{env_slug}",
        f"BffSubscriptionsAuth-{env_slug}",
        f"BffSubscriptionsCloudWatch-{env_slug}",
        f"BffSubscriptionsData-{env_slug}",
        f"BffSubscriptionsStage-{env_slug}",
    ]


@pytest.mark.parametrize("env_slug", ["development", "production"])
def test_every_route_requires_a_custom_authorizer_and_the_auth_routes_only_when_the_origin_is_enforced(tmp_path: Path, env_slug: str) -> None:
    app = build_app(code_path=tmp_path)
    when_enforced = {"Fn::If": ["OriginVerifyEnforced", "CUSTOM", "NONE"]}

    authorizations = _get_route_authorizations(app, env_slug)

    assert authorizations == [
        ("GET /auth/callback", when_enforced),
        ("GET /auth/login", when_enforced),
        ("GET /auth/session", when_enforced),
        ("GET /v1/identities/me", "CUSTOM"),
        ("POST /auth/logout", when_enforced),
        ("POST /auth/refresh", when_enforced),
    ]


@pytest.mark.parametrize(
    ("env_slug", "callback_urls", "logout_urls"),
    [("development", ["https://localhost:3001/api/auth/callback"], ["http://localhost:3000"]), ("production", [], [])],
)
def test_only_the_development_web_client_lets_the_local_web_sign_in(
    tmp_path: Path, env_slug: str, callback_urls: list[str], logout_urls: list[str]
) -> None:
    stacks = [child for child in build_app(code_path=tmp_path).node.children if isinstance(child, Stack)]
    data = next(stack for stack in stacks if stack.stack_name == f"BffSubscriptionsData-{env_slug}")
    clients = list(Template.from_stack(data).find_resources("AWS::Cognito::UserPoolClient").values())
    assert len(clients) == 1, "expected exactly one web client"

    properties = clients[0]["Properties"]

    assert [url for url in properties["CallbackURLs"] if isinstance(url, str)] == callback_urls
    assert [url for url in properties["LogoutURLs"] if isinstance(url, str)] == logout_urls
