import pytest

from bff_subscriptions.web.config.app_config import MissingConfigError, read_env

pytestmark = pytest.mark.unit


def test_read_env_returns_the_variable() -> None:
    assert read_env("SESSIONS_TABLE_NAME", env={"SESSIONS_TABLE_NAME": "sessions"}) == "sessions"


def test_missing_variable_names_itself() -> None:
    with pytest.raises(MissingConfigError, match=r"^environment variable SESSIONS_TABLE_NAME is not set$"):
        read_env("SESSIONS_TABLE_NAME", env={})
