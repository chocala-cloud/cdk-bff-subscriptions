from typing import Any

from aws_lambda_powertools.event_handler import Response
from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2

from bff_subscriptions.web.common.util.adapter.http.cookie import LOGIN_COOKIE, build_cookie
from bff_subscriptions.web.common.util.adapter.http.headers import get_forwarded_host_name
from bff_subscriptions.web.common.util.adapter.http.responses import build_redirect
from bff_subscriptions.web.domain.model.login_screen import LoginScreen
from bff_subscriptions.web.domain.model.session_policy import LOGIN_STATE_LIFETIME
from bff_subscriptions.web.domain.port.inbound.start_login_port import StartLoginInputValue, StartLoginPort


def handle(event: dict[str, Any], port: StartLoginPort) -> Response[str]:
    request = APIGatewayProxyEventV2(event)
    screen = LoginScreen.SIGN_UP if request.get_query_string_value("screen") == "signup" else LoginScreen.SIGN_IN

    started_login = port.handle(
        StartLoginInputValue(
            return_to=request.get_query_string_value("returnTo"), screen=screen, forwarded_host_name=get_forwarded_host_name(request)
        )
    )

    login_cookie = build_cookie(LOGIN_COOKIE, started_login.encrypted_login_state, int(LOGIN_STATE_LIFETIME.total_seconds()))
    return build_redirect(started_login.authorization_url, cookies=[login_cookie])
