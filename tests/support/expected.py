import json
import re
from collections.abc import Mapping
from typing import Any

from ulid import ULID

ULID_PLACEHOLDER = "<ulid>"
TIMESTAMP_PLACEHOLDER = "<timestamp>"
TOKEN_PLACEHOLDER = "<token>"  # noqa: S105 - a placeholder, not a token
SECONDS_PLACEHOLDER = "<seconds>"
_PATTERNS = {
    ULID_PLACEHOLDER: r"[0-9A-HJKMNP-TV-Z]{26}",
    TIMESTAMP_PLACEHOLDER: r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z",
    TOKEN_PLACEHOLDER: r"[A-Za-z0-9_-]+",
    SECONDS_PLACEHOLDER: r"\d+",
}
_PLACEHOLDERS = re.compile("|".join(re.escape(placeholder) for placeholder in _PATTERNS))


def to_json_response(response: Mapping[str, Any]) -> dict[str, Any]:
    body = response.get("body")
    return {**response, "body": json.loads(body) if isinstance(body, str) else body}


def assert_matches(actual: object, expected: object) -> None:
    _assert_matches(actual, expected, "$")


def _assert_matches(actual: object, expected: object, path: str) -> None:
    if isinstance(expected, dict) and isinstance(actual, dict):
        _assert_dicts_match(actual, expected, path)
        return
    if isinstance(expected, list) and isinstance(actual, list):
        _assert_lists_match(actual, expected, path)
        return
    if expected == ULID_PLACEHOLDER:
        assert _is_ulid(actual), f"{path}: {actual!r} is not a ULID"
        return
    if isinstance(expected, str) and _PLACEHOLDERS.search(expected):
        assert _matches_template(actual, expected), f"{path}: {actual!r} does not match {expected!r}"
        return
    assert _is_same_value(actual, expected), f"{path}: expected {expected!r}, got {actual!r}"


def _assert_dicts_match(actual: dict[Any, Any], expected: dict[Any, Any], path: str) -> None:
    assert actual.keys() == expected.keys(), f"{path}: keys {sorted(actual)} != {sorted(expected)}"
    for key, value in expected.items():
        _assert_matches(actual[key], value, f"{path}.{key}")


def _assert_lists_match(actual: list[Any], expected: list[Any], path: str) -> None:
    assert len(actual) == len(expected), f"{path}: length {len(actual)} != {len(expected)}"
    for index, value in enumerate(expected):
        _assert_matches(actual[index], value, f"{path}[{index}]")


def _is_same_value(actual: object, expected: object) -> bool:
    # Python takes True == 1 and 1.0 == 1; JSON does not
    return type(actual) is type(expected) and actual == expected


def _matches_template(actual: object, template: str) -> bool:
    if not isinstance(actual, str):
        return False
    literals = _PLACEHOLDERS.split(template)
    placeholders = _PLACEHOLDERS.findall(template)
    pattern = re.escape(literals[0]) + "".join(
        _PATTERNS[placeholder] + re.escape(literal) for placeholder, literal in zip(placeholders, literals[1:], strict=True)
    )
    return re.fullmatch(pattern, actual) is not None


def _is_ulid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        return str(ULID.from_str(value)) == value
    except ValueError:
        return False
