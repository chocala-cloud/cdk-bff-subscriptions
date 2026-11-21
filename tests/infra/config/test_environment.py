import dataclasses
import re

import pytest

from tests.support.factory.config import TEST_EXTRA_CALLBACK_URL, TEST_EXTRA_LOGOUT_URL, create_config

pytestmark = pytest.mark.infra


def test_environment_is_immutable() -> None:
    config = create_config()

    with pytest.raises(dataclasses.FrozenInstanceError):
        config.account = "222222222222"  # type: ignore[misc]  # asserting frozen


def test_slug_must_be_the_lowercase_name() -> None:
    with pytest.raises(ValueError, match="env_slug 'development' must be 'production'"):
        create_config(env="PRODUCTION", env_slug="development")


def test_environment_has_no_extra_urls_by_default() -> None:
    config = create_config()

    assert (config.extra_callback_urls, config.extra_logout_urls) == ((), ())


def test_environment_keeps_its_extra_callback_and_logout_urls() -> None:
    config = create_config(extra_callback_urls=(TEST_EXTRA_CALLBACK_URL,), extra_logout_urls=(TEST_EXTRA_LOGOUT_URL,))

    assert (config.extra_callback_urls, config.extra_logout_urls) == (("https://localhost:3001/api/auth/callback",), ("http://localhost:3000",))


@pytest.mark.parametrize(
    "logout_url",
    ["https://landing.test", "http://localhost", "http://localhost:3000", "http://localhost:3000/signed-out"],
    ids=["https", "localhost", "localhost-port", "localhost-path"],
)
def test_extra_logout_url_may_be_https_or_local_http(logout_url: str) -> None:
    assert create_config(extra_logout_urls=(logout_url,)).extra_logout_urls == (logout_url,)


@pytest.mark.parametrize(
    "callback_url",
    [
        "http://localhost:3001/api/auth/callback",
        "localhost:3001/api/auth/callback",
        "https://",
        "https://localhost:3001/api/auth/callback#done",
        "https://localhost:3001/api/auth/callback,https://evil.test",
        "https://localhost:3001/api/auth/callback ",
    ],
    ids=["http", "no-scheme", "no-host", "fragment", "comma", "whitespace"],
)
def test_extra_callback_url_must_be_https(callback_url: str) -> None:
    with pytest.raises(ValueError, match=rf"^extra callback URL {re.escape(repr(callback_url))} must be https$"):
        create_config(extra_callback_urls=(TEST_EXTRA_CALLBACK_URL, callback_url))


@pytest.mark.parametrize(
    "logout_url",
    ["http://landing.test", "http://localhost.evil.test", "http://localhost:port", "ftp://localhost:3000", "http://localhost:3000#done", "https://"],
    ids=["remote-http", "localhost-prefix", "bad-port", "other-scheme", "fragment", "no-host"],
)
def test_extra_logout_url_must_be_https_or_local_http(logout_url: str) -> None:
    with pytest.raises(ValueError, match=rf"^extra logout URL {re.escape(repr(logout_url))} must be https or http://localhost$"):
        create_config(extra_logout_urls=(TEST_EXTRA_LOGOUT_URL, logout_url))
