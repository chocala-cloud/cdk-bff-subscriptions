from typing import Any

from aws_lambda_powertools.event_handler import Response
from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2

from bff_subscriptions.web.common.util.adapter.http.cookie import LOGIN_COOKIE, SESSION_COOKIE, build_cookie, build_expired_cookie, get_cookie
from bff_subscriptions.web.common.util.adapter.http.responses import build_empty, build_redirect
from bff_subscriptions.web.domain.model.errors import LoginRejectedError
from bff_subscriptions.web.domain.port.inbound.complete_login_port import CompleteLoginInputValue, CompleteLoginPort


def handle(event: dict[str, Any], port: CompleteLoginPort) -> Response[str]:
    request = APIGatewayProxyEventV2(event)
    code = request.get_query_string_value("code")
    state = request.get_query_string_value("state")
    encrypted_login_state = get_cookie(request, LOGIN_COOKIE)
    if code is None or state is None or encrypted_login_state is None:
        return _reject()

    try:
        completed_login = port.handle(CompleteLoginInputValue(code=code, state=state, encrypted_login_state=encrypted_login_state))
    except LoginRejectedError:
        return _reject()

    session_cookie = build_cookie(SESSION_COOKIE, completed_login.session_id, completed_login.max_age)
    return build_redirect(completed_login.return_to, cookies=[session_cookie, build_expired_cookie(LOGIN_COOKIE)])


def _reject() -> Response[str]:
    return build_empty(401, cookies=[build_expired_cookie(LOGIN_COOKIE)])
