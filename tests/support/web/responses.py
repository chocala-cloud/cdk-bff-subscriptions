from aws_lambda_powertools.event_handler import Response


def to_set_cookie_headers(response: Response[str]) -> list[str]:
    return [str(cookie) for cookie in response.cookies]
