from functools import lru_cache
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.adapter.inbound.http.login_controller import handle
from bff_subscriptions.domain.port.inbound.login_port import LoginPort

logger = Logger()


@lru_cache(maxsize=1)
def _build_port() -> LoginPort:
    from bff_subscriptions.config.app_config import AppConfig
    from bff_subscriptions.domain.usecase.login_use_case import LoginUseCase

    config = AppConfig.load()
    return LoginUseCase(env_slug=config.env_slug)


@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_HTTP)
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return handle(event, _build_port())
