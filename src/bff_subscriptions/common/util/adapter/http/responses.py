import json
from collections.abc import Mapping
from typing import Any

_NO_STORE = {"Cache-Control": "private, no-store"}


def build_redirect(location: str, cookies: list[str]) -> dict[str, Any]:
    return {"statusCode": 302, "headers": {"Location": location, **_NO_STORE}, "cookies": cookies}


def build_json(status_code: int, body: Mapping[str, object], cookies: list[str]) -> dict[str, Any]:
    headers = {"Content-Type": "application/json", **_NO_STORE}
    return {"statusCode": status_code, "headers": headers, "cookies": cookies, "body": json.dumps(body)}


def build_empty(status_code: int, cookies: list[str]) -> dict[str, Any]:
    return {"statusCode": status_code, "headers": {**_NO_STORE}, "cookies": cookies}
