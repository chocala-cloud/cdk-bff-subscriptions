from dataclasses import dataclass
from typing import cast

from aws_lambda_powertools.utilities.typing import LambdaContext

AUTHENTICATION_FUNCTION = "bff-subscriptions-authentication-function-development"
AUTHORIZATION_SESSION_FUNCTION = "bff-subscriptions-authorization-session-function-development"
AUTHORIZATION_ORIGIN_FUNCTION = "bff-subscriptions-authorization-origin-function-development"


@dataclass(frozen=True)
class _LambdaContextStub:
    function_name: str
    invoked_function_arn: str
    memory_limit_in_mb: int = 1024
    aws_request_id: str = "00000000-0000-0000-0000-000000000000"


def create_lambda_context(function_name: str) -> LambdaContext:
    arn = f"arn:aws:lambda:eu-west-1:111111111111:function:{function_name}"
    return cast(LambdaContext, _LambdaContextStub(function_name=function_name, invoked_function_arn=arn))
