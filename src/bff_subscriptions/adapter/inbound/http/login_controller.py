from typing import Any

from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2

from bff_subscriptions.common.util.adapter.cookie import LOGIN_COOKIE, build_cookie
from bff_subscriptions.domain.model.session_policy import LOGIN_STATE_LIFETIME
from bff_subscriptions.domain.port.inbound.start_login_port import StartLoginInputValue, StartLoginPort

_NO_STORE = {"Cache-Control": "private, no-store"}


def handle(event: dict[str, Any], port: StartLoginPort) -> dict[str, Any]:
    request = APIGatewayProxyEventV2(event)

    started_login = port.handle(StartLoginInputValue(return_to=request.get_query_string_value("returnTo")))
    login_cookie = build_cookie(name=LOGIN_COOKIE, value=started_login.encrypted_login_state, max_age=int(LOGIN_STATE_LIFETIME.total_seconds()))
    return {"statusCode": 302, "headers": {"Location": started_login.authorization_url, **_NO_STORE}, "cookies": [login_cookie]}
