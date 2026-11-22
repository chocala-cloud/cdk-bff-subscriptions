from datetime import timedelta

import pytest

from bff_subscriptions.web.domain.model.errors import SessionNotFoundError
from bff_subscriptions.web.domain.port.inbound.get_session_port import GetSessionInputValue
from bff_subscriptions.web.domain.usecase.get_session_use_case import GetSessionUseCase
from tests.support.factory.session import NOW, SESSION
from tests.support.web.stubs import SessionRepositoryStub

pytestmark = pytest.mark.unit


@pytest.fixture
def repository() -> SessionRepositoryStub:
    return SessionRepositoryStub(sessions={"session-1": SESSION})


def test_valid_session_is_read_by_its_id(repository: SessionRepositoryStub) -> None:
    use_case = GetSessionUseCase(session_repository=repository, clock=lambda: NOW + timedelta(days=1))

    assert use_case.handle(GetSessionInputValue(session_id="session-1")) == SESSION


def test_expired_session_is_not_found_and_left_to_the_ttl(repository: SessionRepositoryStub) -> None:
    use_case = GetSessionUseCase(session_repository=repository, clock=lambda: NOW + timedelta(days=8))

    with pytest.raises(SessionNotFoundError):
        use_case.handle(GetSessionInputValue(session_id="session-1"))

    assert repository.sessions == {"session-1": SESSION}


def test_unknown_session_is_not_found(repository: SessionRepositoryStub) -> None:
    with pytest.raises(SessionNotFoundError):
        GetSessionUseCase(session_repository=repository).handle(GetSessionInputValue(session_id="guess"))
