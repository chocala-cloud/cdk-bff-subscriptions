from typing import Any

from aws_lambda_powertools.utilities.data_classes.api_gateway_authorizer_event import APIGatewayAuthorizerEventV2, APIGatewayAuthorizerResponseV2

from bff_subscriptions.web.common.util.adapter.http.cookie import SESSION_COOKIE, get_cookie
from bff_subscriptions.web.domain.model.errors import SessionNotFoundError
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.port.inbound.authorize_session_port import AuthorizeSessionInputValue, AuthorizeSessionPort


def handle(event: dict[str, Any], port: AuthorizeSessionPort) -> dict[str, Any]:
    session_id = get_cookie(APIGatewayAuthorizerEventV2(event), SESSION_COOKIE)
    if session_id is None:
        return _unauthorized()

    try:
        session = port.handle(AuthorizeSessionInputValue(session_id=session_id))
    except SessionNotFoundError:
        return _unauthorized()

    return _allow(session)


def _allow(session: Session) -> dict[str, Any]:
    context = {"identityId": session.identity_id}
    if session.person_id is not None:
        context["personId"] = session.person_id
    response: dict[str, Any] = APIGatewayAuthorizerResponseV2(authorize=True, context=context).asdict()
    return response


def _unauthorized() -> dict[str, Any]:
    # HTTP API answers this payload with a 401
    return {"errorMessage": "Unauthorized"}
