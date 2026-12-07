from functools import lru_cache
from typing import TYPE_CHECKING, Any

from aws_lambda_powertools import Logger
from aws_lambda_powertools.event_handler import APIGatewayHttpResolver, Response
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.web.adapter.inbound.http import (
    callback_controller,
    identity_controller,
    login_controller,
    logout_controller,
    refresh_controller,
    session_controller,
)
from bff_subscriptions.web.domain.port.inbound.complete_login_port import CompleteLoginPort
from bff_subscriptions.web.domain.port.inbound.get_identity_port import GetIdentityPort
from bff_subscriptions.web.domain.port.inbound.get_session_port import GetSessionPort
from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutPort
from bff_subscriptions.web.domain.port.inbound.refresh_session_port import RefreshSessionPort
from bff_subscriptions.web.domain.port.inbound.start_login_port import StartLoginPort

if TYPE_CHECKING:
    from aws_lambda_powertools.utilities.parameters import SecretsProvider
    from mypy_boto3_dynamodb.service_resource import DynamoDBServiceResource

logger = Logger()
app = APIGatewayHttpResolver()

_COGNITO_TIMEOUT_SECONDS = 3.0


@app.get("/auth/login")
def start_login() -> Response[str]:
    return login_controller.handle(app.current_event.raw_event, _build_start_login_port())


@app.get("/auth/callback")
def complete_login() -> Response[str]:
    return callback_controller.handle(app.current_event.raw_event, _build_complete_login_port())


@app.get("/auth/session")
def get_session() -> Response[str]:
    return session_controller.handle(app.current_event.raw_event, _build_get_session_port())


@app.post("/auth/refresh")
def refresh_session() -> Response[str]:
    return refresh_controller.handle(app.current_event.raw_event, _build_refresh_session_port())


@app.post("/auth/logout")
def logout() -> Response[str]:
    return logout_controller.handle(app.current_event.raw_event, _build_logout_port())


@app.get("/v1/identities/me")
def get_identity() -> Response[str]:
    return identity_controller.handle(app.current_event.raw_event, _build_get_identity_port())


@lru_cache(maxsize=1)
def _get_dynamodb() -> DynamoDBServiceResource:
    import boto3

    return boto3.resource("dynamodb")


@lru_cache(maxsize=1)
def _get_secrets() -> SecretsProvider:
    from aws_lambda_powertools.utilities.parameters import SecretsProvider

    return SecretsProvider()


@lru_cache(maxsize=1)
def _build_start_login_port() -> StartLoginPort:
    from functools import partial

    from bff_subscriptions.web.adapter.outbound.aesgcm.aes_gcm_login_state_encryption_client import AesGcmLoginStateEncryptionClient
    from bff_subscriptions.web.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
    from bff_subscriptions.web.adapter.outbound.secretsmanager.login_state_secret import get_login_state_secret
    from bff_subscriptions.web.config.app_config import read_env, read_env_list
    from bff_subscriptions.web.domain.usecase.start_login_use_case import StartLoginUseCase

    return StartLoginUseCase(
        login_state_encryption_client=AesGcmLoginStateEncryptionClient(
            read_secret=partial(get_login_state_secret, _get_secrets(), read_env("LOGIN_STATE_SECRET_ARN"))
        ),
        authorization_server_client=CognitoAuthorizationServerClient(domain=read_env("COGNITO_DOMAIN"), client_id=read_env("COGNITO_CLIENT_ID")),
        redirect_uri=read_env("COGNITO_REDIRECT_URI"),
        extra_redirect_uris=read_env_list("COGNITO_EXTRA_REDIRECT_URIS"),
    )


@lru_cache(maxsize=1)
def _build_complete_login_port() -> CompleteLoginPort:
    from functools import partial

    import boto3
    import httpx
    import jwt

    from bff_subscriptions.auth.config.identity_internal_client_config import build_identity_internal_client
    from bff_subscriptions.web.adapter.outbound.aesgcm.aes_gcm_login_state_encryption_client import AesGcmLoginStateEncryptionClient
    from bff_subscriptions.web.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
    from bff_subscriptions.web.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
    from bff_subscriptions.web.adapter.outbound.internal.internal_identity_client import InternalIdentityClient
    from bff_subscriptions.web.adapter.outbound.kms.kms_encryption_client import KmsEncryptionClient
    from bff_subscriptions.web.adapter.outbound.secretsmanager.client_secret import get_client_secret
    from bff_subscriptions.web.adapter.outbound.secretsmanager.login_state_secret import get_login_state_secret
    from bff_subscriptions.web.config.app_config import read_env, read_optional_env
    from bff_subscriptions.web.domain.usecase.complete_login_use_case import CompleteLoginUseCase

    dynamodb = _get_dynamodb()
    secrets = _get_secrets()
    client_id = read_env("COGNITO_CLIENT_ID")
    issuer = read_env("COGNITO_ISSUER_URL")

    return CompleteLoginUseCase(
        login_state_encryption_client=AesGcmLoginStateEncryptionClient(
            read_secret=partial(get_login_state_secret, secrets, read_env("LOGIN_STATE_SECRET_ARN"))
        ),
        encryption_client=KmsEncryptionClient(kms=boto3.client("kms"), key_arn=read_env("SESSION_KEY_ARN")),
        authorization_server_client=CognitoAuthorizationServerClient(
            domain=read_env("COGNITO_DOMAIN"),
            client_id=client_id,
            http=httpx.Client(timeout=_COGNITO_TIMEOUT_SECONDS),
            read_client_secret=partial(get_client_secret, secrets, read_env("COGNITO_CLIENT_SECRET_ARN")),
            jwks_client=jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json"),
            issuer=issuer,
            endpoint_url=read_optional_env("COGNITO_ENDPOINT_URL"),
        ),
        identity_client=InternalIdentityClient(identity_internal_client=build_identity_internal_client()),
        session_repository=DynamoDbSessionRepository(table=dynamodb.Table(read_env("SESSIONS_TABLE_NAME"))),
    )


@lru_cache(maxsize=1)
def _build_get_session_port() -> GetSessionPort:
    from bff_subscriptions.web.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
    from bff_subscriptions.web.config.app_config import read_env
    from bff_subscriptions.web.domain.usecase.get_session_use_case import GetSessionUseCase

    table = _get_dynamodb().Table(read_env("SESSIONS_TABLE_NAME"))
    return GetSessionUseCase(session_repository=DynamoDbSessionRepository(table=table))


@lru_cache(maxsize=1)
def _build_refresh_session_port() -> RefreshSessionPort:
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
    from bff_subscriptions.web.domain.usecase.refresh_session_use_case import RefreshSessionUseCase

    dynamodb = _get_dynamodb()
    issuer = read_env("COGNITO_ISSUER_URL")

    return RefreshSessionUseCase(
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
def _build_get_identity_port() -> GetIdentityPort:
    from bff_subscriptions.auth.config.identity_internal_client_config import build_identity_internal_client
    from bff_subscriptions.web.adapter.outbound.internal.internal_identity_client import InternalIdentityClient
    from bff_subscriptions.web.domain.usecase.get_identity_use_case import GetIdentityUseCase

    return GetIdentityUseCase(identity_client=InternalIdentityClient(identity_internal_client=build_identity_internal_client()))


@lru_cache(maxsize=1)
def _build_logout_port() -> LogoutPort:
    from bff_subscriptions.web.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
    from bff_subscriptions.web.adapter.outbound.dynamodb.dynamodb_session_repository import DynamoDbSessionRepository
    from bff_subscriptions.web.config.app_config import read_env, read_env_list
    from bff_subscriptions.web.domain.usecase.logout_use_case import LogoutUseCase

    return LogoutUseCase(
        session_repository=DynamoDbSessionRepository(table=_get_dynamodb().Table(read_env("SESSIONS_TABLE_NAME"))),
        authorization_server_client=CognitoAuthorizationServerClient(domain=read_env("COGNITO_DOMAIN"), client_id=read_env("COGNITO_CLIENT_ID")),
        logout_uri=read_env("COGNITO_LOGOUT_URI"),
        extra_logout_uris=read_env_list("COGNITO_EXTRA_LOGOUT_URIS"),
    )


@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_HTTP)
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return app.resolve(event, context)
