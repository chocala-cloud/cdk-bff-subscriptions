from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.utilities.data_classes.api_gateway_authorizer_event import APIGatewayAuthorizerEventV2, APIGatewayAuthorizerResponseV2

from bff_subscriptions.web.common.util.adapter.http.headers import get_origin_verify_header
from bff_subscriptions.web.domain.model.errors import OriginRejectedError
from bff_subscriptions.web.domain.model.origin_verify import OriginCheck
from bff_subscriptions.web.domain.port.inbound.verify_origin_port import VerifyOriginInputValue, VerifyOriginPort

logger = Logger(child=True)

_LET_THROUGH = (OriginCheck.MISSING, OriginCheck.MISMATCH)


def handle(event: dict[str, Any], port: VerifyOriginPort) -> dict[str, Any]:
    origin_header = get_origin_verify_header(APIGatewayAuthorizerEventV2(event))
    try:
        origin_check = port.handle(VerifyOriginInputValue(origin_header=origin_header))
    except OriginRejectedError as error:
        logger.warning("Origin header rejected", extra={"originCheck": str(error)})
        return _forbidden()
    if origin_check in _LET_THROUGH:
        logger.warning("Origin header let through", extra={"originCheck": origin_check})

    return _allow()


def _allow() -> dict[str, Any]:
    response: dict[str, Any] = APIGatewayAuthorizerResponseV2(authorize=True).asdict()
    return response


def _forbidden() -> dict[str, Any]:
    # HTTP API answers isAuthorized false with a 403
    response: dict[str, Any] = APIGatewayAuthorizerResponseV2(authorize=False).asdict()
    return response
