from urllib.parse import urlsplit

from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2
from aws_lambda_powertools.utilities.data_classes.api_gateway_authorizer_event import APIGatewayAuthorizerEventV2

_ORIGIN_VERIFY_HEADER = "x-amzn-waf-origin-verify"


def get_forwarded_host_name(request: APIGatewayProxyEventV2) -> str | None:
    forwarded_host = request.headers.get("x-forwarded-host")
    if not forwarded_host:
        return None
    return urlsplit(f"//{forwarded_host}").hostname


def get_origin_verify_header(request: APIGatewayAuthorizerEventV2) -> str | None:
    # .headers raises KeyError on an authorizer event without headers: the authorizer would answer 500, not deny
    if request.get("headers") is None:
        return None
    return request.headers.get(_ORIGIN_VERIFY_HEADER) or None
