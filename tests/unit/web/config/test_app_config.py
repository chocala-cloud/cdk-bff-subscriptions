import pytest

from bff_subscriptions.web.config.app_config import MissingConfigError, read_env, read_env_list, read_optional_env

pytestmark = pytest.mark.unit


def test_read_env_returns_the_variable() -> None:
    assert read_env("SESSIONS_TABLE_NAME", env={"SESSIONS_TABLE_NAME": "sessions"}) == "sessions"


def test_missing_variable_names_itself() -> None:
    with pytest.raises(MissingConfigError, match=r"^environment variable SESSIONS_TABLE_NAME is not set$"):
        read_env("SESSIONS_TABLE_NAME", env={})


def test_read_optional_env_returns_the_variable() -> None:
    assert read_optional_env("COGNITO_ENDPOINT_URL", env={"COGNITO_ENDPOINT_URL": "http://localhost:8080"}) == "http://localhost:8080"


def test_missing_optional_variable_is_none() -> None:
    assert read_optional_env("COGNITO_ENDPOINT_URL", env={}) is None


@pytest.mark.parametrize(
    ("value", "expected"),
    [("https://localhost:3001/api/auth/callback", ("https://localhost:3001/api/auth/callback",)), ("a,b", ("a", "b")), ("", ())],
    ids=["one", "two", "none"],
)
def test_read_env_list_splits_the_variable_on_commas(value: str, expected: tuple[str, ...]) -> None:
    assert read_env_list("COGNITO_EXTRA_REDIRECT_URIS", env={"COGNITO_EXTRA_REDIRECT_URIS": value}) == expected


def test_missing_list_variable_names_itself() -> None:
    with pytest.raises(MissingConfigError, match=r"^environment variable COGNITO_EXTRA_REDIRECT_URIS is not set$"):
        read_env_list("COGNITO_EXTRA_REDIRECT_URIS", env={})
