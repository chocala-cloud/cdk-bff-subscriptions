from datetime import timedelta

import pytest

from bff_subscriptions.web.domain.model.errors import SessionNotFoundError
from bff_subscriptions.web.domain.model.identity import Identity
from bff_subscriptions.web.domain.model.token import TokenSet
from bff_subscriptions.web.domain.port.inbound.refresh_session_port import RefreshSessionInputValue
from bff_subscriptions.web.domain.usecase.refresh_session_use_case import RefreshSessionUseCase
from tests.support.factory.session import NOW, create_session
from tests.support.web.stubs import (
    AuthorizationServerClientStub,
    EncryptionClientStub,
    IdentityClientStub,
    SessionRepositoryStub,
)

pytestmark = pytest.mark.unit

_OLD_SESSION_ID = "old-session-id"


@pytest.fixture
def repository() -> SessionRepositoryStub:
    session = create_session(session_id=_OLD_SESSION_ID, person_id=None, encrypted_refresh_token="refresh-token:refresh-1")
    return SessionRepositoryStub(sessions={_OLD_SESSION_ID: session})


def _use_case(
    repository: SessionRepositoryStub,
    *,
    rejects: bool = False,
    authorization_server_client: AuthorizationServerClientStub | None = None,
    identity_client: IdentityClientStub | None = None,
    elapsed: timedelta = timedelta(hours=2),
) -> RefreshSessionUseCase:
    return RefreshSessionUseCase(
        session_repository=repository,
        encryption_client=EncryptionClientStub(),
        authorization_server_client=authorization_server_client or AuthorizationServerClientStub(rejects=rejects),
        identity_client=identity_client or IdentityClientStub(by_subject={"sub-ana": Identity("identity-ana", "person-ana", "ana@example.com")}),
        clock=lambda: NOW + elapsed,
    )


def test_refresh_rotates_the_session_id_and_picks_up_the_person(repository: SessionRepositoryStub) -> None:
    issued = _use_case(repository).handle(RefreshSessionInputValue(session_id=_OLD_SESSION_ID))

    assert issued.session_id != _OLD_SESSION_ID
    assert list(repository.sessions) == [issued.session_id]
    assert issued.session.person_id == "person-ana"


def test_refresh_asks_cognito_with_the_decrypted_refresh_token(repository: SessionRepositoryStub) -> None:
    authorization_server_client = AuthorizationServerClientStub()

    _use_case(repository, authorization_server_client=authorization_server_client).handle(RefreshSessionInputValue(session_id=_OLD_SESSION_ID))

    assert authorization_server_client.refreshed == ["refresh-1"]


def test_refresh_writes_the_email_of_the_new_id_token(repository: SessionRepositoryStub) -> None:
    authorization_server_client = AuthorizationServerClientStub(tokens=TokenSet(id_token="new-id-token", refresh_token="refresh-token"))
    identity_client = IdentityClientStub(by_subject={"sub-ana": Identity("identity-ana", "person-ana", "ana@old.example")})

    _use_case(repository, authorization_server_client=authorization_server_client, identity_client=identity_client).handle(
        RefreshSessionInputValue(session_id=_OLD_SESSION_ID)
    )

    assert authorization_server_client.claimed == ["new-id-token"]
    assert identity_client.email_updates == [authorization_server_client.claims]


def test_rotated_session_stores_the_new_refresh_token_encrypted(repository: SessionRepositoryStub) -> None:
    issued = _use_case(repository).handle(RefreshSessionInputValue(session_id=_OLD_SESSION_ID))

    assert issued.session.encrypted_refresh_token == "refresh-token:refresh-token"  # noqa: S105  # a placeholder ciphertext, not a secret


def test_rotated_session_leaves_its_id_and_timestamps_to_the_repository(repository: SessionRepositoryStub) -> None:
    issued = _use_case(repository).handle(RefreshSessionInputValue(session_id=_OLD_SESSION_ID))

    assert (issued.session.session_id, issued.session.created_at, issued.session.updated_at) == (None, None, None)


def test_rotation_keeps_the_absolute_lifetime(repository: SessionRepositoryStub) -> None:
    issued = _use_case(repository).handle(RefreshSessionInputValue(session_id=_OLD_SESSION_ID))

    session = issued.session
    assert (session.expires_at, session.revalidated_at, session.last_seen_at) == (
        NOW + timedelta(days=30),
        NOW + timedelta(hours=2),
        NOW + timedelta(hours=2),
    )
    assert issued.max_age == 2584800


def test_refused_refresh_ends_the_session(repository: SessionRepositoryStub) -> None:
    with pytest.raises(SessionNotFoundError):
        _use_case(repository, rejects=True).handle(RefreshSessionInputValue(session_id=_OLD_SESSION_ID))

    assert repository.sessions == {}


def test_unknown_session_is_not_found(repository: SessionRepositoryStub) -> None:
    with pytest.raises(SessionNotFoundError):
        _use_case(repository).handle(RefreshSessionInputValue(session_id="someone-elses-guess"))


def test_expired_session_is_not_refreshed_and_left_to_the_ttl(repository: SessionRepositoryStub) -> None:
    expired = repository.sessions[_OLD_SESSION_ID]

    with pytest.raises(SessionNotFoundError):
        _use_case(repository, elapsed=timedelta(days=8)).handle(RefreshSessionInputValue(session_id=_OLD_SESSION_ID))

    assert repository.sessions == {_OLD_SESSION_ID: expired}


def test_session_of_a_vanished_identity_ends_without_an_email_write(repository: SessionRepositoryStub) -> None:
    identity_client = IdentityClientStub()

    with pytest.raises(SessionNotFoundError):
        _use_case(repository, identity_client=identity_client).handle(RefreshSessionInputValue(session_id=_OLD_SESSION_ID))

    assert (repository.sessions, identity_client.email_updates) == ({}, [])
