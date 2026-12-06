from functools import lru_cache
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.web.adapter.inbound.authorizer.origin_authorizer_controller import handle
from bff_subscriptions.web.domain.port.inbound.verify_origin_port import VerifyOriginPort

logger = Logger()


@lru_cache(maxsize=1)
def _build_verify_origin_port() -> VerifyOriginPort:
    import boto3

    from bff_subscriptions.web.adapter.outbound.secretsmanager.secrets_manager_origin_secret_client import SecretsManagerOriginSecretClient
    from bff_subscriptions.web.config.app_config import read_env
    from bff_subscriptions.web.domain.model.origin_verify import OriginVerifyMode
    from bff_subscriptions.web.domain.usecase.verify_origin_use_case import VerifyOriginUseCase

    return VerifyOriginUseCase(
        origin_secret_client=SecretsManagerOriginSecretClient(
            secretsmanager=boto3.client("secretsmanager"), secret_name=read_env("ORIGIN_VERIFY_SECRET_NAME")
        ),
        mode=OriginVerifyMode(read_env("ORIGIN_VERIFY_MODE")),
    )


@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_HTTP)
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return handle(event, _build_verify_origin_port())
