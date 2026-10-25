import json
from dataclasses import dataclass
from typing import Any

from aws_lambda_powertools.utilities.parser import parse
from aws_lambda_powertools.utilities.parser.models import APIGatewayProxyEventV2Model
from pydantic import Json

from bff_subscriptions.domain.port.inbound.login_port import LoginInputValue, LoginPort


class LoginEvent(APIGatewayProxyEventV2Model):
    body: Json[LoginBody]  # type: ignore[assignment]  # Powertools types body as str | BaseModel; Json narrows it


@dataclass
class LoginBody:
    username: str
    password: str


def handle(event: dict[str, Any], port: LoginPort) -> dict[str, Any]:
    request = parse(event=event, model=LoginEvent)

    user = port.handle(LoginInputValue(request.body.username, request.body.password))
    response_body = {
        "username": user.username,
    }
    return {"statusCode": 200, "headers": {"Content-Type": "application/json"}, "body": json.dumps(response_body)}
