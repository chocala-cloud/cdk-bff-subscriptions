from dataclasses import dataclass, field
from typing import cast

from aws_lambda_powertools.utilities.typing import LambdaContext

from bff_subscriptions.domain.model.user import User
from bff_subscriptions.domain.port.inbound.login_port import LoginInputValue, LoginPort


@dataclass
class LoginPortStub(LoginPort):
    user: User = field(default_factory=lambda: User(username="ana.avila"))
    received: list[LoginInputValue] = field(default_factory=list)

    def handle(self, login_input_value: LoginInputValue) -> User:
        self.received.append(login_input_value)
        return self.user


@dataclass(frozen=True)
class _LambdaContextStub:
    function_name: str = "bff-subscriptions-authentication-login-function-development"
    memory_limit_in_mb: int = 512
    invoked_function_arn: str = "arn:aws:lambda:eu-west-1:111111111111:function:bff-subscriptions-authentication-login-function-development"
    aws_request_id: str = "00000000-0000-0000-0000-000000000000"


def create_lambda_context() -> LambdaContext:
    return cast(LambdaContext, _LambdaContextStub())
