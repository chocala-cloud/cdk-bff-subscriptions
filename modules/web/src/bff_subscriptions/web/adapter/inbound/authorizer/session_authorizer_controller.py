from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.data_classes.api_gateway_authorizer_event import APIGatewayAuthorizerEventV2, APIGatewayAuthorizerResponseV2

from bff_subscriptions.web.common.util.adapter.http.cookie import SESSION_COOKIE, get_cookie
from bff_subscriptions.web.common.util.adapter.http.headers import get_origin_verify_header
from bff_subscriptions.web.domain.model.errors import OriginRejectedError, SessionNotFoundError
from bff_subscriptions.web.domain.model.origin_verify import OriginCheck
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.port.inbound.authorize_session_port import AuthorizeSessionInputValue, AuthorizeSessionPort
from bff_subscriptions.web.domain.port.inbound.verify_origin_port import VerifyOriginInputValue, VerifyOriginPort

logger = Logger(child=True)

_LET_THROUGH = (OriginCheck.MISSING, OriginCheck.MISMATCH)


def handle(event: dict[str, Any], verify_origin_port: VerifyOriginPort, authorize_session_port: AuthorizeSessionPort) -> dict[str, Any]:
    request = APIGatewayAuthorizerEventV2(event)
    try:
        origin_check = verify_origin_port.handle(VerifyOriginInputValue(origin_header=get_origin_verify_header(request)))
    except OriginRejectedError as error:
        logger.warning("Origin header rejected", extra={"originCheck": str(error)})
        return _forbidden()
    if origin_check in _LET_THROUGH:
        logger.warning("Origin header let through", extra={"originCheck": origin_check})

    session_id = get_cookie(request, SESSION_COOKIE)
    if session_id is None:
        return _unauthorized()

    try:
        session = authorize_session_port.handle(AuthorizeSessionInputValue(session_id=session_id))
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


def _forbidden() -> dict[str, Any]:
    # HTTP API answers isAuthorized false with a 403
    response: dict[str, Any] = APIGatewayAuthorizerResponseV2(authorize=False).asdict()
    return response
