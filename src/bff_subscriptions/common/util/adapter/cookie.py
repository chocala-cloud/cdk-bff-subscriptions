from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2

SESSION_COOKIE = "__Host-avl-session"
LOGIN_COOKIE = "__Host-avl-login"


def build_cookie(name: str, value: str, max_age: int) -> str:
    return f"{name}={value}; Max-Age={max_age}; Path=/; Secure; HttpOnly; SameSite=Lax"


def build_expired_cookie(name: str) -> str:
    return build_cookie(name, "", 0)


def get_cookie(request: APIGatewayProxyEventV2, name: str) -> str | None:
    for cookie in request.cookies:
        cookie_name, _, value = cookie.partition("=")
        if cookie_name.strip() == name:
            return value
    return None
