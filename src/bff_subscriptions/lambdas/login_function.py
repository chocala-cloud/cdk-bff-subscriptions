from functools import lru_cache
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.adapter.inbound.http.login_controller import handle
from bff_subscriptions.domain.port.inbound.start_login_port import StartLoginPort

logger = Logger()


@lru_cache(maxsize=1)
def _build_port() -> StartLoginPort:
    import boto3

    from bff_subscriptions.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
    from bff_subscriptions.adapter.outbound.kms.kms_encryption_client import KmsEncryptionClient
    from bff_subscriptions.config.app_config import read_env
    from bff_subscriptions.domain.usecase.start_login_use_case import StartLoginUseCase

    return StartLoginUseCase(
        encryption_client=KmsEncryptionClient(kms=boto3.client("kms"), key_arn=read_env("SESSION_KEY_ARN")),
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
