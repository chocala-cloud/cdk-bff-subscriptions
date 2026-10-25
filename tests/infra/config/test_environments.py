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
