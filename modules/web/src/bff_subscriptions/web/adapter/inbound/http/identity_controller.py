from typing import Any

from aws_lambda_powertools.event_handler import Response
from aws_lambda_powertools.utilities.data_classes import APIGatewayProxyEventV2

from bff_subscriptions.web.common.util.adapter.http.responses import build_empty, build_json
from bff_subscriptions.web.domain.model.errors import IdentityNotFoundError
from bff_subscriptions.web.domain.port.inbound.get_identity_port import GetIdentityInputValue, GetIdentityPort


def handle(event: dict[str, Any], port: GetIdentityPort) -> Response[str]:
    identity_id = APIGatewayProxyEventV2(event).request_context.authorizer.get_lambda.get("identityId")
    if identity_id is None:
        return build_empty(401, cookies=[])

    try:
        identity = port.handle(GetIdentityInputValue(identity_id=identity_id))
    except IdentityNotFoundError:
        return build_json(404, {"message": "identity not found"}, cookies=[])

    body = {"identityId": identity.identity_id, "personId": identity.person_id, "email": identity.email}
    return build_json(200, body, cookies=[])
