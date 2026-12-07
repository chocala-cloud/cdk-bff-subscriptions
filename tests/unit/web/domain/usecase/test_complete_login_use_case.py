from datetime import timedelta

import pytest

from bff_subscriptions.web.domain.model.errors import LoginRejectedError
from bff_subscriptions.web.domain.model.identity import Identity
from bff_subscriptions.web.domain.model.login_state import LoginState
from bff_subscriptions.web.domain.port.inbound.complete_login_port import CompleteLoginInputValue
from bff_subscriptions.web.domain.usecase.complete_login_use_case import CompleteLoginUseCase
from tests.support.factory.session import NOW
from tests.support.web.stubs import (
    AuthorizationServerClientStub,
    EncryptionClientStub,
    IdentityClientStub,
    LoginStateEncryptionClientStub,
    SessionRepositoryStub,
)

pytestmark = pytest.mark.unit

_LOGIN_STATE = LoginState(
    state="state-1", code_verifier="verifier-1", return_to="/invite/abc", redirect_uri="https://localhost:3001/api/auth/callback", issued_at=NOW
)


def _encrypted(login_state: LoginState = _LOGIN_STATE) -> str:
    return LoginStateEncryptionClientStub().encrypt_login_state(login_state)


def _use_case(
    *,
    identity_client: IdentityClientStub | None = None,
    repository: SessionRepositoryStub | None = None,
    authorization_server_client: AuthorizationServerClientStub | None = None,
    elapsed: timedelta = timedelta(minutes=1),
) -> CompleteLoginUseCase:
    return CompleteLoginUseCase(
        login_state_encryption_client=LoginStateEncryptionClientStub(),
        encryption_client=EncryptionClientStub(),
        authorization_server_client=authorization_server_client or AuthorizationServerClientStub(),
        identity_client=identity_client or IdentityClientStub(),
        session_repository=repository or SessionRepositoryStub(),
        clock=lambda: NOW + elapsed,
    )


def test_known_identity_opens_a_session_without_creating_one() -> None:
    identity_client = IdentityClientStub(by_subject={"sub-ana": Identity("identity-ana", "person-ana", "ana@example.com")})
    repository = SessionRepositoryStub()

    completed = _use_case(identity_client=identity_client, repository=repository).handle(
        CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state=_encrypted())
    )

    session = repository.sessions[completed.session_id]
    assert (session.identity_id, session.person_id, completed.return_to) == ("identity-ana", "person-ana", "/invite/abc")
    assert identity_client.created == []


def test_unknown_subject_creates_an_identity_without_a_person() -> None:
    identity_client = IdentityClientStub()
    repository = SessionRepositoryStub()

    completed = _use_case(identity_client=identity_client, repository=repository).handle(
        CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state=_encrypted())
    )

    session = repository.sessions[completed.session_id]
    assert (session.identity_id, session.person_id) == ("identity-new", None)
    assert [claims.subject for claims in identity_client.created] == ["sub-ana"]


def test_known_identity_gets_the_email_of_the_id_token() -> None:
    identity_client = IdentityClientStub(by_subject={"sub-ana": Identity("identity-ana", "person-ana", "ana@old.example")})
    authorization_server_client = AuthorizationServerClientStub()

    _use_case(identity_client=identity_client, authorization_server_client=authorization_server_client).handle(
        CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state=_encrypted())
    )

    assert authorization_server_client.claimed == ["id-token"]
    assert identity_client.email_updates == [authorization_server_client.claims]


def test_new_identity_is_created_with_the_email_and_not_updated_again() -> None:
    identity_client = IdentityClientStub()
    authorization_server_client = AuthorizationServerClientStub()

    _use_case(identity_client=identity_client, authorization_server_client=authorization_server_client).handle(
        CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state=_encrypted())
    )

    assert (identity_client.created, identity_client.email_updates) == ([authorization_server_client.claims], [])


def test_session_lasts_thirty_days_from_the_login() -> None:
    repository = SessionRepositoryStub()

    completed = _use_case(repository=repository).handle(CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state=_encrypted()))

    session = repository.sessions[completed.session_id]
    assert (session.expires_at, completed.max_age) == (NOW + timedelta(minutes=1, days=30), 2592000)


def test_code_is_exchanged_with_the_verifier_and_the_redirect_uri_from_the_cookie() -> None:
    authorization_server_client = AuthorizationServerClientStub()

    _use_case(authorization_server_client=authorization_server_client).handle(
        CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state=_encrypted())
    )

    assert authorization_server_client.exchanged == [("code-1", "verifier-1", "https://localhost:3001/api/auth/callback")]


def test_session_stores_the_refresh_token_encrypted() -> None:
    repository = SessionRepositoryStub()

    _use_case(repository=repository).handle(CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state=_encrypted()))

    assert [session.encrypted_refresh_token for session in repository.sessions.values()] == ["refresh-token:refresh-token"]


def test_login_state_is_accepted_just_before_ten_minutes() -> None:
    use_case = _use_case(elapsed=timedelta(minutes=10) - timedelta(milliseconds=1))

    completed = use_case.handle(CompleteLoginInputValue(code="code-1", state="state-1", encrypted_login_state=_encrypted()))

    assert completed.return_to == "/invite/abc"


@pytest.mark.parametrize(
    ("state", "encrypted_login_state", "elapsed", "message"),
    [
        ("forged", _encrypted(), timedelta(minutes=1), "^state does not match the login cookie$"),
        ("ünïcode", _encrypted(), timedelta(minutes=1), "^state does not match the login cookie$"),
        ("state-1", _encrypted(), timedelta(minutes=10), "^login state expired$"),
        ("state-1", "refresh-token:not-a-login-state", timedelta(minutes=1), "^login cookie cannot be decrypted$"),
    ],
    ids=["mismatching-state", "non-ascii-state", "at-ten-minutes", "wrong-purpose"],
)
def test_callback_is_rejected(state: str, encrypted_login_state: str, elapsed: timedelta, message: str) -> None:
    use_case = _use_case(elapsed=elapsed)

    with pytest.raises(LoginRejectedError, match=message):
        use_case.handle(CompleteLoginInputValue(code="code-1", state=state, encrypted_login_state=encrypted_login_state))


def test_rejected_code_rejects_the_login() -> None:
    use_case = _use_case(authorization_server_client=AuthorizationServerClientStub(rejects=True))

    with pytest.raises(LoginRejectedError, match=r"^Cognito rejected the authorization code$"):
        use_case.handle(CompleteLoginInputValue(code="used-code", state="state-1", encrypted_login_state=_encrypted()))
