from functools import lru_cache
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.adapter.inbound.http.session_controller import handle
from bff_subscriptions.domain.port.inbound.get_session_port import GetSessionPort

logger = Logger()


@lru_cache(maxsize=1)
def _build_port() -> GetSessionPort:
    import boto3

    from bff_subscriptions.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
    from bff_subscriptions.config.app_config import read_env
    from bff_subscriptions.domain.usecase.get_session_use_case import GetSessionUseCase

    table = boto3.resource("dynamodb").Table(read_env("SESSIONS_TABLE_NAME"))
    return GetSessionUseCase(session_repository=DynamoDbSessionRepository(table=table))


@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_HTTP)
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return handle(event, _build_port())
