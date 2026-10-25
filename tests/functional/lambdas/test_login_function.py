import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from bff_subscriptions.config.app_config import MissingConfigError
from bff_subscriptions.lambdas import login_function
from tests.support.stubs import create_lambda_context

pytestmark = pytest.mark.functional

_EVENT = Path(__file__).resolve().parents[1] / "events" / "http_api_v2_login.json"


def _load_event() -> dict[str, Any]:
    event: dict[str, Any] = json.loads(_EVENT.read_text())
    return event


@pytest.fixture(autouse=True)
def fresh_wiring() -> Iterator[None]:
    # handler caches its port for the life of the process; each test wires from its own environment
    login_function._build_port.cache_clear()
    yield
    login_function._build_port.cache_clear()


def test_handler_logs_the_user_in(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENV_SLUG", "development")

    response = login_function.handler(_load_event(), create_lambda_context())

    assert response["statusCode"] == 200
    assert json.loads(response["body"]) == {"username": "ana"}


def test_handler_without_env_slug_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ENV_SLUG", raising=False)

    with pytest.raises(MissingConfigError, match="ENV_SLUG"):
        login_function.handler(_load_event(), create_lambda_context())
