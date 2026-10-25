import dataclasses

import pytest

from tests.support.factory.config import create_config

pytestmark = pytest.mark.infra


def test_environment_is_immutable() -> None:
    config = create_config()

    with pytest.raises(dataclasses.FrozenInstanceError):
        config.account = "222222222222"  # type: ignore[misc]  # asserting frozen


def test_slug_must_be_the_lowercase_name() -> None:
    with pytest.raises(ValueError, match="env_slug 'development' must be 'production'"):
        create_config(env="PRODUCTION", env_slug="development")
