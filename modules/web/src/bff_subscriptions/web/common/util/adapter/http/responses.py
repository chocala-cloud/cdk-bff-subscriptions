import json
from collections.abc import Mapping

from aws_lambda_powertools.event_handler import Response, content_types
from aws_lambda_powertools.shared.cookies import Cookie

_NO_STORE = {"Cache-Control": "private, no-store"}


def build_redirect(location: str, cookies: list[Cookie]) -> Response[str]:
    return Response(status_code=302, headers={"Location": location, **_NO_STORE}, cookies=cookies)


def build_json(status_code: int, body: Mapping[str, object], cookies: list[Cookie]) -> Response[str]:
    return Response(status_code=status_code, content_type=content_types.APPLICATION_JSON, headers=_NO_STORE, cookies=cookies, body=json.dumps(body))


def build_empty(status_code: int, cookies: list[Cookie]) -> Response[str]:
    return Response(status_code=status_code, headers=_NO_STORE, cookies=cookies)
