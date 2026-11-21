from urllib.parse import urlsplit

from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2


def get_forwarded_host_name(request: APIGatewayProxyEventV2) -> str | None:
    forwarded_host = request.headers.get("x-forwarded-host")
    if not forwarded_host:
        return None
    return urlsplit(f"//{forwarded_host}").hostname
