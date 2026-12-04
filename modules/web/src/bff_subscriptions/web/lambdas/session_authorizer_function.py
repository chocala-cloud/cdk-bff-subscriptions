from functools import lru_cache
from typing import TYPE_CHECKING, Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.web.adapter.inbound.authorizer.session_authorizer_controller import handle
from bff_subscriptions.web.domain.port.inbound.authorize_session_port import AuthorizeSessionPort
from bff_subscriptions.web.domain.port.inbound.verify_origin_port import VerifyOriginPort

if TYPE_CHECKING:
    from aws_lambda_powertools.utilities.parameters import SecretsProvider

logger = Logger()

# API Gateway waits 10 seconds for an authorizer: a slow Cognito must not use them up
_COGNITO_TIMEOUT_SECONDS = 2.0


@lru_cache(maxsize=1)
def _get_secrets() -> SecretsProvider:
    from aws_lambda_powertools.utilities.parameters import SecretsProvider

    return SecretsProvider()


@lru_cache(maxsize=1)
def _build_authorize_session_port() -> AuthorizeSessionPort:
    from functools import partial

    import boto3
    import httpx
    import jwt

    from bff_subscriptions.auth.config.identity_internal_client_config import build_identity_internal_client
    from bff_subscriptions.web.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
    from bff_subscriptions.web.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
    from bff_subscriptions.web.adapter.outbound.internal.internal_identity_client import InternalIdentityClient
    from bff_subscriptions.web.adapter.outbound.kms.kms_encryption_client import KmsEncryptionClient
    from bff_subscriptions.web.adapter.outbound.secretsmanager.client_secret import get_client_secret
    from bff_subscriptions.web.config.app_config import read_env, read_optional_env
    from bff_subscriptions.web.domain.usecase.authorize_session_use_case import AuthorizeSessionUseCase

    dynamodb = boto3.resource("dynamodb")
    issuer = read_env("COGNITO_ISSUER_URL")

    return AuthorizeSessionUseCase(
        session_repository=DynamoDbSessionRepository(table=dynamodb.Table(read_env("SESSIONS_TABLE_NAME"))),
        encryption_client=KmsEncryptionClient(kms=boto3.client("kms"), key_arn=read_env("SESSION_KEY_ARN")),
        authorization_server_client=CognitoAuthorizationServerClient(
            domain=read_env("COGNITO_DOMAIN"),
            client_id=read_env("COGNITO_CLIENT_ID"),
            http=httpx.Client(timeout=_COGNITO_TIMEOUT_SECONDS),
            read_client_secret=partial(get_client_secret, _get_secrets(), read_env("COGNITO_CLIENT_SECRET_ARN")),
            jwks_client=jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", timeout=_COGNITO_TIMEOUT_SECONDS),
            issuer=issuer,
            endpoint_url=read_optional_env("COGNITO_ENDPOINT_URL"),
        ),
        identity_client=InternalIdentityClient(identity_internal_client=build_identity_internal_client()),
    )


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
    return handle(event, _build_verify_origin_port(), _build_authorize_session_port())
