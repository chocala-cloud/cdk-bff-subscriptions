import json
from pathlib import Path
from typing import Any

_TESTS = Path(__file__).resolve().parents[1]


def get_layer(test_path: Path) -> str:
    return test_path.resolve().relative_to(_TESTS).parts[0]


def require_container_layer(test_path: Path) -> None:
    if get_layer(test_path) == "unit":
        raise RuntimeError(f"{test_path.name}: a unit test never uses a container")


def build_fixture_path(layer: str, *parts: str) -> Path:
    return _TESTS.joinpath(layer, "fixtures", *parts)


def load_json(layer: str, *parts: str) -> Any:
    return json.loads(build_fixture_path(layer, *parts).read_text())


def load_event(layer: str, name: str) -> dict[str, Any]:
    event: dict[str, Any] = load_json(layer, "events", f"{name}.json")
    return event


def load_response(layer: str, name: str) -> dict[str, Any]:
    response: dict[str, Any] = load_json(layer, "responses", f"{name}.json")
    return response
