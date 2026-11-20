import pytest

from bff_subscriptions.auth.config.app_config import MissingConfigError, read_env

pytestmark = pytest.mark.unit


def test_read_env_returns_the_variable() -> None:
    assert read_env("IDENTITIES_TABLE_ARN", env={"IDENTITIES_TABLE_ARN": "identities"}) == "identities"


def test_missing_variable_names_itself() -> None:
    with pytest.raises(MissingConfigError, match=r"^environment variable IDENTITIES_TABLE_ARN is not set$"):
        read_env("IDENTITIES_TABLE_ARN", env={})
