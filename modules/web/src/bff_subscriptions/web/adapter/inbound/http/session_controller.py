from typing import Any

from aws_lambda_powertools.event_handler import Response
from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2

from bff_subscriptions.web.common.util.adapter.http.cookie import SESSION_COOKIE, build_expired_cookie, get_cookie
from bff_subscriptions.web.common.util.adapter.http.responses import build_empty, build_json
from bff_subscriptions.web.common.util.adapter.timestamps import to_timestamp
from bff_subscriptions.web.domain.model.errors import SessionNotFoundError
from bff_subscriptions.web.domain.port.inbound.get_session_port import GetSessionInputValue, GetSessionPort


def handle(event: dict[str, Any], port: GetSessionPort) -> Response[str]:
    session_id = get_cookie(APIGatewayProxyEventV2(event), SESSION_COOKIE)
    if session_id is None:
        return build_empty(401, cookies=[])

    try:
        session = port.handle(GetSessionInputValue(session_id=session_id))
    except SessionNotFoundError:
        return build_empty(401, cookies=[build_expired_cookie(SESSION_COOKIE)])

    body = {"identityId": session.identity_id, "personId": session.person_id, "expiresAt": to_timestamp(session.expires_at)}
    return build_json(200, body, cookies=[])
