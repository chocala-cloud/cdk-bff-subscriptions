from dataclasses import replace

import pytest

from bff_subscriptions.auth.adapter.inbound.internal.identity_internal_client import (
    CreateIdentityRequest,
    IdentityInternalClient,
    IdentityInternalClientError,
    IdentityResponse,
    UpdateIdentityEmailRequest,
)
from bff_subscriptions.auth.domain.model.errors import InternalServerError
from bff_subscriptions.auth.domain.usecase.create_identity_use_case import CreateIdentityUseCase
from bff_subscriptions.auth.domain.usecase.find_identity_by_subject_use_case import FindIdentityBySubjectUseCase
from bff_subscriptions.auth.domain.usecase.get_identity_use_case import GetIdentityUseCase
from bff_subscriptions.auth.domain.usecase.update_identity_email_use_case import UpdateIdentityEmailUseCase
from tests.support.auth.stubs import IdentityClientStub
from tests.support.factory.identity import ANA

pytestmark = pytest.mark.integration


def _create_client(identity_client: IdentityClientStub) -> IdentityInternalClient:
    return IdentityInternalClient(
        find_identity_by_subject_port=FindIdentityBySubjectUseCase(identity_client=identity_client),
        get_identity_port=GetIdentityUseCase(identity_client=identity_client),
        create_identity_port=CreateIdentityUseCase(identity_client=identity_client),
        update_identity_email_port=UpdateIdentityEmailUseCase(identity_client=identity_client),
    )


@pytest.mark.parametrize(
    ("subject", "expected"),
    [
        ("sub-ana", IdentityResponse(identity_id="identity-ana", person_id="person-ana", email="ana@example.com")),
        ("sub-leo", IdentityResponse(identity_id="identity-leo", person_id=None, email=None)),
        ("sub-new", None),
    ],
    ids=["linked", "not-linked-yet", "unknown"],
)
def test_identity_found_by_subject_is_answered_as_a_response(subject: str, expected: IdentityResponse | None) -> None:
    client = _create_client(IdentityClientStub())

    assert client.find_by_subject(subject) == expected


@pytest.mark.parametrize(
    ("identity_id", "expected"),
    [("identity-ana", IdentityResponse(identity_id="identity-ana", person_id="person-ana", email="ana@example.com")), ("identity-guess", None)],
    ids=["known", "unknown"],
)
def test_identity_found_by_id_is_answered_as_a_response(identity_id: str, expected: IdentityResponse | None) -> None:
    client = _create_client(IdentityClientStub())

    assert client.find_by_identity_id(identity_id) == expected


def test_create_passes_the_subject_and_the_username_and_answers_the_new_identity() -> None:
    identity_client = IdentityClientStub()

    response = _create_client(identity_client).create(
        CreateIdentityRequest(subject="sub-new", username="new", email="new@example.com", email_verified=False)
    )

    assert response == IdentityResponse(identity_id="identity-new", person_id=None, email="new@example.com")
    assert identity_client.created == [("sub-new", "new", "new@example.com", False)]


def test_create_failure_is_an_internal_client_error() -> None:
    client = _create_client(IdentityClientStub(failure=InternalServerError("CreateIdentity failed: Unhandled")))

    with pytest.raises(IdentityInternalClientError, match=r"^CreateIdentity failed: Unhandled$"):
        client.create(CreateIdentityRequest(subject="sub-new", username="new", email="new@example.com", email_verified=False))


def test_update_email_writes_the_email_of_the_request_on_the_identity_of_its_subject() -> None:
    identity_client = IdentityClientStub()

    _create_client(identity_client).update_email(UpdateIdentityEmailRequest(subject="sub-ana", email="ana@new.example", email_verified=False))

    assert identity_client.updated == [replace(ANA, email="ana@new.example", email_verified=False)]


def test_update_email_failure_is_an_internal_client_error() -> None:
    client = _create_client(IdentityClientStub())

    with pytest.raises(IdentityInternalClientError, match=r"^no identity of 'sub-new' to update the email of$"):
        client.update_email(UpdateIdentityEmailRequest(subject="sub-new", email="new@example.com", email_verified=True))
