from typing import Any

from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2

from bff_subscriptions.common.util.adapter.http.cookie import LOGIN_COOKIE, build_cookie
from bff_subscriptions.common.util.adapter.http.responses import build_redirect
from bff_subscriptions.domain.model.session_policy import LOGIN_STATE_LIFETIME
from bff_subscriptions.domain.port.inbound.start_login_port import StartLoginInputValue, StartLoginPort


def handle(event: dict[str, Any], port: StartLoginPort) -> dict[str, Any]:
    request = APIGatewayProxyEventV2(event)

    started_login = port.handle(StartLoginInputValue(return_to=request.get_query_string_value("returnTo")))

    login_cookie = build_cookie(LOGIN_COOKIE, started_login.encrypted_login_state, int(LOGIN_STATE_LIFETIME.total_seconds()))
    return build_redirect(started_login.authorization_url, cookies=[login_cookie])
