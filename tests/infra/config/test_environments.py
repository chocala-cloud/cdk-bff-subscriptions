import pytest

from infra.config.environments import environments

pytestmark = pytest.mark.infra


def test_environments_are_keyed_by_name_with_their_slug() -> None:
    assert set(environments) == {"DEVELOPMENT", "PRODUCTION"}
    for key, config in environments.items():
        assert config.env == key
        assert config.env_slug == key.lower()


def test_accounts_and_regions() -> None:
    assert environments["DEVELOPMENT"].account == "068889454979"
    assert environments["PRODUCTION"].account == "792289066708"
    assert {config.region for config in environments.values()} == {"eu-west-1"}


def test_only_production_is_termination_protected() -> None:
    assert environments["PRODUCTION"].termination_protection is True
    assert environments["DEVELOPMENT"].termination_protection is False


def test_github_deploys_main_in_dev_and_owner_tags_approved_in_prod() -> None:
    development = environments["DEVELOPMENT"].github
    production = environments["PRODUCTION"].github

    assert (development.deploy_ref, development.deploy_environment, development.deploy_actor_id) == ("refs/heads/main", None, None)
    assert (production.deploy_ref, production.deploy_environment, production.deploy_actor_id) == ("refs/tags/v*", "production", "12084834")


def test_only_development_lets_the_local_web_sign_in() -> None:
    development = environments["DEVELOPMENT"]
    production = environments["PRODUCTION"]

    assert (development.extra_callback_urls, development.extra_logout_urls) == (
        ("https://localhost:3001/api/auth/callback",),
        ("http://localhost:3000",),
    )
    assert (production.extra_callback_urls, production.extra_logout_urls) == ((), ())
