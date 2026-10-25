import pytest

from bff_subscriptions.domain.model.user import User
from bff_subscriptions.domain.port.inbound.login_port import LoginInputValue
from bff_subscriptions.domain.usecase.login_use_case import LoginUseCase

pytestmark = pytest.mark.unit


def test_login_returns_a_user_with_the_given_username() -> None:
    user = LoginUseCase(env_slug="development").handle(LoginInputValue(username="ana", password="s3cr3t"))

    assert user == User(username="ana")
