from aws_lambda_powertools.utilities import parameters

_CACHE_SECONDS = 300


def get_login_state_secret(secret_arn: str) -> str:
    secret = parameters.get_secret(secret_arn, max_age=_CACHE_SECONDS)
    if not isinstance(secret, str):
        raise TypeError(f"secret {secret_arn} does not hold a string")
    return secret
