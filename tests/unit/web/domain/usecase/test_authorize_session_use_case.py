from dataclasses import dataclass, replace
from datetime import timedelta

import pytest

from bff_subscriptions.web.domain.model.errors import SessionNotFoundError
from bff_subscriptions.web.domain.model.identity import Identity
from bff_subscriptions.web.domain.model.session import Session
from bff_subscriptions.web.domain.model.token import TokenSet
from bff_subscriptions.web.domain.port.inbound.authorize_session_port import AuthorizeSessionInputValue
from bff_subscriptions.web.domain.usecase.authorize_session_use_case import AuthorizeSessionUseCase
from tests.support.factory.session import NOW, create_session
from tests.support.web.stubs import (
    AuthorizationServerClientStub,
    EncryptionClientStub,
    IdentityClientStub,
    SessionRepositoryStub,
)

pytestmark = pytest.mark.unit

_SESSION_ID = "session-1"
_INPUT = AuthorizeSessionInputValue(session_id=_SESSION_ID)


def _session(*, revalidated: timedelta = timedelta(0), last_seen: timedelta = timedelta(0)) -> Session:
    session = create_session(session_id=_SESSION_ID, person_id=None, encrypted_refresh_token="refresh-token:refresh-1")
    return replace(session, revalidated_at=NOW + revalidated, last_seen_at=NOW + last_seen)


@dataclass
class _StaleReadRepositoryStub(SessionRepositoryStub):
    stale: Session | None = None

    def find(self, session_id: str) -> Session | None:
        return self.stale


def _repository(session: Session | None = None) -> SessionRepositoryStub:
    return SessionRepositoryStub(sessions={_SESSION_ID: session or _session()})


def _use_case(
    repository: SessionRepositoryStub,
    *,
    elapsed: timedelta,
    authorization_server_client: AuthorizationServerClientStub | None = None,
    identity_client: IdentityClientStub | None = None,
) -> AuthorizeSessionUseCase:
    return AuthorizeSessionUseCase(
        session_repository=repository,
        encryption_client=EncryptionClientStub(),
        authorization_server_client=authorization_server_client or AuthorizationServerClientStub(),
        identity_client=identity_client or IdentityClientStub(by_subject={"sub-ana": Identity("identity-ana", "person-ana", "ana@example.com")}),
        clock=lambda: NOW + elapsed,
    )


def test_recent_session_is_authorized_without_cognito_or_writes() -> None:
    repository = _repository()
    authorization_server_client = AuthorizationServerClientStub()

    session = _use_case(repository, elapsed=timedelta(minutes=5), authorization_server_client=authorization_server_client).handle(_INPUT)

    assert session == _session()
    assert (authorization_server_client.refreshed, repository.updated) == ([], [])


def test_a_millisecond_before_the_hour_nothing_is_written() -> None:
    repository = _repository()

    _use_case(repository, elapsed=timedelta(minutes=59, seconds=59, milliseconds=999)).handle(_INPUT)

    assert repository.updated == []


def test_at_the_hour_the_session_is_revalidated_and_seen_in_one_write() -> None:
    repository = _repository()
    authorization_server_client = AuthorizationServerClientStub()

    session = _use_case(repository, elapsed=timedelta(hours=1), authorization_server_client=authorization_server_client).handle(_INPUT)

    assert authorization_server_client.refreshed == ["refresh-1"]
    assert repository.updated == [session]
    assert (session.revalidated_at, session.last_seen_at) == (NOW + timedelta(hours=1), NOW + timedelta(hours=1))


def test_revalidation_picks_up_a_person_created_after_the_login() -> None:
    session = _use_case(_repository(), elapsed=timedelta(hours=2)).handle(_INPUT)

    assert session.person_id == "person-ana"


def test_revalidation_keeps_the_session_id_and_the_absolute_lifetime() -> None:
    session = _use_case(_repository(), elapsed=timedelta(hours=2)).handle(_INPUT)

    assert (session.session_id, session.expires_at) == (_SESSION_ID, NOW + timedelta(days=30))


def test_revalidation_writes_the_email_of_the_new_id_token() -> None:
    authorization_server_client = AuthorizationServerClientStub(tokens=TokenSet(id_token="new-id-token", refresh_token="refresh-token"))
    identity_client = IdentityClientStub(by_subject={"sub-ana": Identity("identity-ana", "person-ana", "ana@old.example")})

    _use_case(
        _repository(), elapsed=timedelta(hours=1), authorization_server_client=authorization_server_client, identity_client=identity_client
    ).handle(_INPUT)

    assert authorization_server_client.claimed == ["new-id-token"]
    assert identity_client.email_updates == [authorization_server_client.claims]


@pytest.mark.parametrize(
    ("revalidated", "elapsed"),
    [(timedelta(0), timedelta(minutes=5)), (timedelta(hours=1), timedelta(hours=1, minutes=5))],
    ids=["fresh-session", "due-last-seen-only"],
)
def test_session_not_due_for_revalidation_writes_no_email(revalidated: timedelta, elapsed: timedelta) -> None:
    identity_client = IdentityClientStub(by_subject={"sub-ana": Identity("identity-ana", "person-ana", "ana@example.com")})

    _use_case(_repository(_session(revalidated=revalidated)), elapsed=elapsed, identity_client=identity_client).handle(_INPUT)

    assert identity_client.email_updates == []


def test_a_due_revalidation_leaves_a_recent_last_seen_alone() -> None:
    repository = _repository(_session(last_seen=timedelta(minutes=90)))

    session = _use_case(repository, elapsed=timedelta(hours=2)).handle(_INPUT)

    assert (session.revalidated_at, session.last_seen_at) == (NOW + timedelta(hours=2), NOW + timedelta(minutes=90))


def test_a_due_last_seen_is_written_without_asking_cognito() -> None:
    repository = _repository(_session(revalidated=timedelta(minutes=90)))
    authorization_server_client = AuthorizationServerClientStub()

    session = _use_case(repository, elapsed=timedelta(hours=2), authorization_server_client=authorization_server_client).handle(_INPUT)

    assert authorization_server_client.refreshed == []
    assert (session.revalidated_at, session.last_seen_at) == (NOW + timedelta(minutes=90), NOW + timedelta(hours=2))


def test_session_cognito_refuses_ends() -> None:
    repository = _repository()

    with pytest.raises(SessionNotFoundError):
        _use_case(repository, elapsed=timedelta(hours=2), authorization_server_client=AuthorizationServerClientStub(rejects=True)).handle(_INPUT)

    assert repository.sessions == {}


def test_session_of_a_vanished_identity_ends_without_an_email_write() -> None:
    repository = _repository()
    identity_client = IdentityClientStub()

    with pytest.raises(SessionNotFoundError):
        _use_case(repository, elapsed=timedelta(hours=2), identity_client=identity_client).handle(_INPUT)

    assert (repository.sessions, identity_client.email_updates) == ({}, [])


def test_a_lost_race_still_authorizes_and_keeps_the_winner() -> None:
    winner = replace(_session(), updated_at=NOW + timedelta(minutes=1))
    repository = _StaleReadRepositoryStub(sessions={_SESSION_ID: winner}, stale=_session())

    session = _use_case(repository, elapsed=timedelta(hours=2)).handle(_INPUT)

    assert session.person_id == "person-ana"
    assert repository.sessions == {_SESSION_ID: winner}


@pytest.mark.parametrize(
    ("last_seen", "elapsed"),
    [(timedelta(0), timedelta(days=7)), (timedelta(days=29), timedelta(days=30))],
    ids=["idle-7-days", "absolute-30-days"],
)
def test_expired_session_is_not_found_and_left_to_the_ttl(last_seen: timedelta, elapsed: timedelta) -> None:
    repository = _repository(_session(last_seen=last_seen))
    stored = dict(repository.sessions)

    with pytest.raises(SessionNotFoundError):
        _use_case(repository, elapsed=elapsed).handle(_INPUT)

    assert repository.sessions == stored


def test_unknown_session_is_not_found() -> None:
    with pytest.raises(SessionNotFoundError):
        _use_case(_repository(), elapsed=timedelta(minutes=5)).handle(AuthorizeSessionInputValue(session_id="someone-elses-guess"))
