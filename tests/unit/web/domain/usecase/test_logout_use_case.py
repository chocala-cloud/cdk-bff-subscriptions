import pytest

from bff_subscriptions.web.domain.port.inbound.logout_port import LogoutInputValue
from bff_subscriptions.web.domain.usecase.logout_use_case import LogoutUseCase
from tests.support.factory.session import SESSION
from tests.support.web.stubs import AuthorizationServerClientStub, SessionRepositoryStub

pytestmark = pytest.mark.unit

_LANDING = "https://landing.test"
_LOCAL_LANDING = "http://localhost:3000"


def _logout_from(forwarded_host_name: str | None, extra_logout_uris: tuple[str, ...] = (_LOCAL_LANDING,)) -> str:
    use_case = LogoutUseCase(
        session_repository=SessionRepositoryStub(),
        authorization_server_client=AuthorizationServerClientStub(),
        logout_uri=_LANDING,
        extra_logout_uris=extra_logout_uris,
    )
    return use_case.handle(LogoutInputValue(session_id=None, forwarded_host_name=forwarded_host_name))


def test_logout_deletes_the_session_and_answers_the_logout_url() -> None:
    repository = SessionRepositoryStub(sessions={"session-1": SESSION})

    logout_url = LogoutUseCase(
        session_repository=repository, authorization_server_client=AuthorizationServerClientStub(), logout_uri=_LANDING
    ).handle(LogoutInputValue(session_id="session-1", forwarded_host_name=None))

    assert (logout_url, repository.sessions) == ("https://auth.test/logout?logout_uri=https://landing.test", {})


def test_logout_without_session_still_answers_the_logout_url() -> None:
    use_case = LogoutUseCase(
        session_repository=SessionRepositoryStub(), authorization_server_client=AuthorizationServerClientStub(), logout_uri=_LANDING
    )

    assert use_case.handle(LogoutInputValue(session_id=None, forwarded_host_name=None)) == "https://auth.test/logout?logout_uri=https://landing.test"


def test_logout_from_the_host_of_an_extra_logout_url_returns_to_it() -> None:
    assert _logout_from("localhost") == "https://auth.test/logout?logout_uri=http://localhost:3000"


@pytest.mark.parametrize("forwarded_host_name", [None, "app.test", "localhost.evil.test"], ids=["no-header", "app", "suffix"])
def test_logout_from_any_other_host_returns_to_the_landing(forwarded_host_name: str | None) -> None:
    assert _logout_from(forwarded_host_name) == "https://auth.test/logout?logout_uri=https://landing.test"


def test_logout_without_extra_logout_urls_always_returns_to_the_landing() -> None:
    assert _logout_from("localhost", extra_logout_uris=()) == "https://auth.test/logout?logout_uri=https://landing.test"


def test_logout_picks_the_extra_logout_url_on_its_own_host() -> None:
    assert _logout_from("localhost", extra_logout_uris=("https://preview.test", _LOCAL_LANDING)) == (
        "https://auth.test/logout?logout_uri=http://localhost:3000"
    )
