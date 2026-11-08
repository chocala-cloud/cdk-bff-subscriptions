import json
from pathlib import Path
from typing import Any

_TESTS = Path(__file__).resolve().parents[1]


def load_event(layer: str, name: str) -> dict[str, Any]:
    event: dict[str, Any] = json.loads((_TESTS / layer / "events" / f"http_api_v2_auth_{name}.json").read_text())
    return event


def load_authorizer_event(layer: str, name: str) -> dict[str, Any]:
    event: dict[str, Any] = json.loads((_TESTS / layer / "events" / f"api_gateway_authorizer_v2_{name}.json").read_text())
    return event
