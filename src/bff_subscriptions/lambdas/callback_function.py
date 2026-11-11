from functools import lru_cache
from typing import Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.adapter.inbound.http.callback_controller import handle
from bff_subscriptions.domain.port.inbound.complete_login_port import CompleteLoginPort

logger = Logger()

_COGNITO_TIMEOUT_SECONDS = 3.0


@lru_cache(maxsize=1)
def _build_port() -> CompleteLoginPort:
    from functools import partial

    import boto3
    import httpx
    import jwt

    from bff_subscriptions.adapter.outbound.aesgcm.aes_gcm_login_state_encryption_client import AesGcmLoginStateEncryptionClient
    from bff_subscriptions.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
    from bff_subscriptions.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
    from bff_subscriptions.adapter.outbound.identity.modulith_identity_client import ModulithIdentityClient
    from bff_subscriptions.adapter.outbound.kms.kms_encryption_client import KmsEncryptionClient
    from bff_subscriptions.adapter.outbound.secretsmanager.client_secret import get_client_secret
    from bff_subscriptions.adapter.outbound.secretsmanager.login_state_secret import get_login_state_secret
    from bff_subscriptions.config.app_config import read_env
    from bff_subscriptions.domain.usecase.complete_login_use_case import CompleteLoginUseCase

    dynamodb = boto3.resource("dynamodb")
    client_id = read_env("COGNITO_CLIENT_ID")
    issuer = read_env("COGNITO_ISSUER_URL")

    return CompleteLoginUseCase(
        login_state_encryption_client=AesGcmLoginStateEncryptionClient(
            read_secret=partial(get_login_state_secret, read_env("LOGIN_STATE_SECRET_ARN"))
        ),
        encryption_client=KmsEncryptionClient(kms=boto3.client("kms"), key_arn=read_env("SESSION_KEY_ARN")),
        authorization_server_client=CognitoAuthorizationServerClient(
            domain=read_env("COGNITO_DOMAIN"),
            client_id=client_id,
            redirect_uri=read_env("COGNITO_REDIRECT_URI"),
            http=httpx.Client(timeout=_COGNITO_TIMEOUT_SECONDS),
            read_client_secret=partial(get_client_secret, read_env("COGNITO_CLIENT_SECRET_ARN")),
            jwks_client=jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json"),
            issuer=issuer,
        ),
        identity_client=ModulithIdentityClient(
            identities=dynamodb.Table(read_env("IDENTITIES_TABLE_ARN")),
            user_pool_id=read_env("COGNITO_USER_POOL_ID"),
            lambda_client=boto3.client("lambda"),
            create_identity_function_arn=read_env("CREATE_IDENTITY_FUNCTION_ARN"),
        ),
        session_repository=DynamoDbSessionRepository(table=dynamodb.Table(read_env("SESSIONS_TABLE_NAME"))),
    )


@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_HTTP)
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return handle(event, _build_port())
