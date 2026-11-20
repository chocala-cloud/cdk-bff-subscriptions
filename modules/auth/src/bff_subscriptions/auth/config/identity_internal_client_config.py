from bff_subscriptions.auth.adapter.inbound.internal.identity_internal_client import IdentityInternalClient


def build_identity_internal_client(*, can_create: bool) -> IdentityInternalClient:
    import boto3

    from bff_subscriptions.auth.adapter.outbound.identity.modulith_identity_client import ModulithIdentityClient
    from bff_subscriptions.auth.config.app_config import read_env
    from bff_subscriptions.auth.domain.usecase.create_identity_use_case import CreateIdentityUseCase
    from bff_subscriptions.auth.domain.usecase.find_identity_by_subject_use_case import FindIdentityBySubjectUseCase
    from bff_subscriptions.auth.domain.usecase.get_identity_use_case import GetIdentityUseCase

    identity_client = ModulithIdentityClient(
        identities=boto3.resource("dynamodb").Table(read_env("IDENTITIES_TABLE_ARN")),
        user_pool_id=read_env("COGNITO_USER_POOL_ID"),
        # Only the callback may create identities: the other functions have neither the variable nor the invoke permission
        lambda_client=boto3.client("lambda") if can_create else None,
        create_identity_function_arn=read_env("CREATE_IDENTITY_FUNCTION_ARN") if can_create else None,
    )
    return IdentityInternalClient(
        find_identity_by_subject_port=FindIdentityBySubjectUseCase(identity_client=identity_client),
        get_identity_port=GetIdentityUseCase(identity_client=identity_client),
        create_identity_port=CreateIdentityUseCase(identity_client=identity_client),
    )
