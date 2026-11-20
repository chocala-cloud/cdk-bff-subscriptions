from aws_lambda_powertools.shared.cookies import Cookie, SameSite
from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2
from aws_lambda_powertools.utilities.data_classes.api_gateway_authorizer_event import APIGatewayAuthorizerEventV2

SESSION_COOKIE = "__Host-avl-session"
LOGIN_COOKIE = "__Host-avl-login"


def build_cookie(name: str, value: str, max_age: int) -> Cookie:
    return Cookie(name, value, path="/", secure=True, http_only=True, max_age=max_age, same_site=SameSite.LAX_MODE)


def build_expired_cookie(name: str) -> Cookie:
    return build_cookie(name, "", 0)


def get_cookie(request: APIGatewayProxyEventV2 | APIGatewayAuthorizerEventV2, name: str) -> str | None:
    # .cookies raises KeyError on an authorizer event without cookies: the authorizer would answer 500, not deny
    cookies: list[str] = request.get("cookies") or []
    for cookie in cookies:
        cookie_name, _, value = cookie.partition("=")
        if cookie_name.strip() == name:
            return value
    return None
