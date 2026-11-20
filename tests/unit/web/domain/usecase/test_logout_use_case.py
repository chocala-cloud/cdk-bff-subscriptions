import pytest

from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutInputValue
from bff_subscriptions.web.domain.usecase.logout_use_case import LogoutUseCase
from tests.support.web.stubs import SESSION, AuthorizationServerClientStub, SessionRepositoryStub

pytestmark = pytest.mark.unit


def test_logout_deletes_the_session_and_answers_the_logout_url() -> None:
    repository = SessionRepositoryStub(sessions={"session-1": SESSION})

    logout_url = LogoutUseCase(session_repository=repository, authorization_server_client=AuthorizationServerClientStub()).handle(
        LogoutInputValue(session_id="session-1")
    )

    assert (logout_url, repository.sessions) == ("https://auth.test/logout", {})


def test_logout_without_session_still_answers_the_logout_url() -> None:
    use_case = LogoutUseCase(session_repository=SessionRepositoryStub(), authorization_server_client=AuthorizationServerClientStub())

    assert use_case.handle(LogoutInputValue(session_id=None)) == "https://auth.test/logout"
