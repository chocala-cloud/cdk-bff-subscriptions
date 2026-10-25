from dataclasses import dataclass

from bff_subscriptions.domain.model.user import User
from bff_subscriptions.domain.port.inbound.login_port import LoginInputValue, LoginPort


@dataclass(frozen=True, slots=True)
class LoginUseCase(LoginPort):
    env_slug: str

    def handle(self, login_input_value: LoginInputValue) -> User:
        # Validate user exists
        # register it
        return User(login_input_value.username)
