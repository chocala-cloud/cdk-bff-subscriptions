from functools import lru_cache
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.adapter.inbound.http.logout_controller import handle
from bff_subscriptions.domain.port.inbound.logout_port import LogoutPort

logger = Logger()


@lru_cache(maxsize=1)
def _build_port() -> LogoutPort:
    import boto3

    from bff_subscriptions.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
    from bff_subscriptions.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
    from bff_subscriptions.config.app_config import read_env
    from bff_subscriptions.domain.usecase.logout_use_case import LogoutUseCase

    return LogoutUseCase(
        session_repository=DynamoDbSessionRepository(table=boto3.resource("dynamodb").Table(read_env("SESSIONS_TABLE_NAME"))),
        authorization_server_client=CognitoAuthorizationServerClient(
            domain=read_env("COGNITO_DOMAIN"),
            client_id=read_env("COGNITO_CLIENT_ID"),
            redirect_uri=read_env("COGNITO_REDIRECT_URI"),
            logout_uri=read_env("COGNITO_LOGOUT_URI"),
        ),
    )


@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_HTTP)
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return handle(event, _build_port())
