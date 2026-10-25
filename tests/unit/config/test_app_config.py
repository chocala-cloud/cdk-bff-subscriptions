import pytest

from bff_subscriptions.config.app_config import AppConfig, MissingConfigError

pytestmark = pytest.mark.unit


def test_load_reads_the_environment_slug() -> None:
    assert AppConfig.load({"ENV_SLUG": "development"}) == AppConfig(env_slug="development")


def test_load_without_env_slug_fails() -> None:
    with pytest.raises(MissingConfigError, match="environment variable ENV_SLUG is not set") as error:
        AppConfig.load({})

    assert isinstance(error.value.__cause__, KeyError)
