from bff_subscriptions.auth.adapter.inbound.internal.identity_internal_client import IdentityInternalClient


def build_identity_internal_client() -> IdentityInternalClient:
    import boto3

    from bff_subscriptions.auth.adapter.outbound.dynamodb.dynamodb_identity_client import DynamoDbIdentityClient
    from bff_subscriptions.auth.config.app_config import read_env
    from bff_subscriptions.auth.domain.usecase.create_identity_use_case import CreateIdentityUseCase
    from bff_subscriptions.auth.domain.usecase.find_identity_by_subject_use_case import FindIdentityBySubjectUseCase
    from bff_subscriptions.auth.domain.usecase.get_identity_use_case import GetIdentityUseCase
    from bff_subscriptions.auth.domain.usecase.update_identity_email_use_case import UpdateIdentityEmailUseCase

    identity_client = DynamoDbIdentityClient(
        identities=boto3.resource("dynamodb").Table(read_env("IDENTITIES_TABLE_ARN")),
        user_pool_id=read_env("COGNITO_USER_POOL_ID"),
    )
    return IdentityInternalClient(
        find_identity_by_subject_port=FindIdentityBySubjectUseCase(identity_client=identity_client),
        get_identity_port=GetIdentityUseCase(identity_client=identity_client),
        create_identity_port=CreateIdentityUseCase(identity_client=identity_client),
        update_identity_email_port=UpdateIdentityEmailUseCase(identity_client=identity_client),
    )
