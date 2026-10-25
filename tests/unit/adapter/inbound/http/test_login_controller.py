import json
from pathlib import Path
from typing import Any

import pytest

from bff_subscriptions.adapter.inbound.http.login_controller import handle
from bff_subscriptions.domain.port.inbound.login_port import LoginInputValue
from tests.support.stubs import LoginPortStub

pytestmark = pytest.mark.unit

_EVENTS = Path(__file__).resolve().parents[3] / "events"


def _load_event(name: str) -> dict[str, Any]:
    event: dict[str, Any] = json.loads((_EVENTS / name).read_text())
    return event


def test_handle_passes_the_credentials_to_the_port() -> None:
    port = LoginPortStub()

    handle(_load_event("http_api_v2_login.json"), port)

    assert port.received == [LoginInputValue(username="ana", password="s3cr3t")]


def test_handle_answers_200_with_the_username_the_port_returns() -> None:
    response = handle(_load_event("http_api_v2_login.json"), LoginPortStub())

    assert response["statusCode"] == 200
    assert response["headers"] == {"Content-Type": "application/json"}
    assert json.loads(response["body"]) == {"username": "ana.avila"}
