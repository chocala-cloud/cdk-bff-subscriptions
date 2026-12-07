from dataclasses import replace

import pytest

from bff_subscriptions.auth.adapter.inbound.internal.identity_internal_client import IdentityInternalClient
from bff_subscriptions.auth.domain.model.errors import InternalServerError as AuthInternalServerError
from bff_subscriptions.auth.domain.usecase.create_identity_use_case import CreateIdentityUseCase
from bff_subscriptions.auth.domain.usecase.find_identity_by_subject_use_case import FindIdentityBySubjectUseCase
from bff_subscriptions.auth.domain.usecase.get_identity_use_case import GetIdentityUseCase
from bff_subscriptions.auth.domain.usecase.update_identity_email_use_case import UpdateIdentityEmailUseCase
from bff_subscriptions.web.adapter.outbound.internal.internal_identity_client import InternalIdentityClient
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.identity import Identity, IdTokenClaims
from tests.support.auth.stubs import IdentityClientStub
from tests.support.factory.identity import ANA

pytestmark = pytest.mark.integration


def _create_client(identity_client: IdentityClientStub) -> InternalIdentityClient:
    return InternalIdentityClient(
        identity_internal_client=IdentityInternalClient(
            find_identity_by_subject_port=FindIdentityBySubjectUseCase(identity_client=identity_client),
            get_identity_port=GetIdentityUseCase(identity_client=identity_client),
            create_identity_port=CreateIdentityUseCase(identity_client=identity_client),
            update_identity_email_port=UpdateIdentityEmailUseCase(identity_client=identity_client),
        )
    )


@pytest.mark.parametrize(
    ("subject", "expected"),
    [("sub-ana", Identity("identity-ana", "person-ana", "ana@example.com")), ("sub-leo", Identity("identity-leo", None, None)), ("sub-new", None)],
    ids=["linked", "not-linked-yet", "unknown"],
)
def test_identity_found_by_subject_becomes_the_web_identity(subject: str, expected: Identity | None) -> None:
    client = _create_client(IdentityClientStub())

    assert client.find_by_subject(subject) == expected


@pytest.mark.parametrize(
    ("identity_id", "expected"),
    [("identity-leo", Identity("identity-leo", None, None)), ("identity-guess", None)],
    ids=["known", "unknown"],
)
def test_identity_found_by_id_becomes_the_web_identity(identity_id: str, expected: Identity | None) -> None:
    client = _create_client(IdentityClientStub())

    assert client.find_by_identity_id(identity_id) == expected


def test_create_sends_the_subject_and_the_username_of_the_id_token() -> None:
    identity_client = IdentityClientStub()

    identity = _create_client(identity_client).create(IdTokenClaims(subject="sub-new", username="new", email="new@example.com", email_verified=False))

    assert identity == Identity(identity_id="identity-new", person_id=None, email="new@example.com")
    assert identity_client.created == [("sub-new", "new", "new@example.com", False)]


def test_create_failure_in_auth_is_an_internal_server_error_of_web() -> None:
    client = _create_client(IdentityClientStub(failure=AuthInternalServerError("CreateIdentity failed: Unhandled")))

    with pytest.raises(InternalServerError, match=r"^CreateIdentity failed: Unhandled$"):
        client.create(IdTokenClaims(subject="sub-new", username="new", email="new@example.com", email_verified=False))


def test_update_email_sends_the_subject_and_the_email_of_the_id_token() -> None:
    identity_client = IdentityClientStub()

    _create_client(identity_client).update_email(IdTokenClaims(subject="sub-ana", username="ana", email="ana@new.example", email_verified=False))

    assert identity_client.updated == [replace(ANA, email="ana@new.example", email_verified=False)]


def test_update_email_failure_in_auth_is_an_internal_server_error_of_web() -> None:
    client = _create_client(IdentityClientStub())

    with pytest.raises(InternalServerError, match=r"^no identity of 'sub-new' to update the email of$"):
        client.update_email(IdTokenClaims(subject="sub-new", username="new", email="new@example.com", email_verified=True))
