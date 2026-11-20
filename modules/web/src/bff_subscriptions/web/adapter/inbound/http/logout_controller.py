from typing import Any

from aws_lambda_powertools.event_handler import Response
from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2

from bff_subscriptions.web.common.util.adapter.http.cookie import SESSION_COOKIE, build_expired_cookie, get_cookie
from bff_subscriptions.web.common.util.adapter.http.responses import build_redirect
from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutInputValue, LogoutPort


def handle(event: dict[str, Any], port: LogoutPort) -> Response[str]:
    session_id = get_cookie(APIGatewayProxyEventV2(event), SESSION_COOKIE)

    logout_url = port.handle(LogoutInputValue(session_id=session_id))

    return build_redirect(logout_url, cookies=[build_expired_cookie(SESSION_COOKIE)])
