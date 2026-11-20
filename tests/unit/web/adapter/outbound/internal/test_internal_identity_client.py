import pytest

from bff_subscriptions.auth.adapter.inbound.internal.identity_internal_client import IdentityInternalClient
from bff_subscriptions.auth.domain.model.errors import InternalServerError as AuthInternalServerError
from bff_subscriptions.auth.domain.usecase.create_identity_use_case import CreateIdentityUseCase
from bff_subscriptions.auth.domain.usecase.find_identity_by_subject_use_case import FindIdentityBySubjectUseCase
from bff_subscriptions.auth.domain.usecase.get_identity_use_case import GetIdentityUseCase
from bff_subscriptions.web.adapter.outbound.internal.internal_identity_client import InternalIdentityClient
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.identity import Identity, IdTokenClaims
from tests.support.auth.stubs import IdentityClientStub

pytestmark = pytest.mark.unit


def _create_client(identity_client: IdentityClientStub) -> InternalIdentityClient:
    return InternalIdentityClient(
        identity_internal_client=IdentityInternalClient(
            find_identity_by_subject_port=FindIdentityBySubjectUseCase(identity_client=identity_client),
            get_identity_port=GetIdentityUseCase(identity_client=identity_client),
            create_identity_port=CreateIdentityUseCase(identity_client=identity_client),
        )
    )


@pytest.mark.parametrize(
    ("subject", "expected"),
    [("sub-ana", Identity("identity-ana", "person-ana")), ("sub-leo", Identity("identity-leo", None)), ("sub-new", None)],
    ids=["linked", "not-linked-yet", "unknown"],
)
def test_identity_found_by_subject_becomes_the_web_identity(subject: str, expected: Identity | None) -> None:
    client = _create_client(IdentityClientStub())

    assert client.find_by_subject(subject) == expected


@pytest.mark.parametrize(
    ("identity_id", "expected"),
    [("identity-leo", Identity("identity-leo", None)), ("identity-guess", None)],
    ids=["known", "unknown"],
)
def test_identity_found_by_id_becomes_the_web_identity(identity_id: str, expected: Identity | None) -> None:
    client = _create_client(IdentityClientStub())

    assert client.find_by_identity_id(identity_id) == expected


def test_create_sends_the_subject_and_the_username_of_the_id_token() -> None:
    identity_client = IdentityClientStub()

    identity = _create_client(identity_client).create(IdTokenClaims(subject="sub-new", username="new"))

    assert identity == Identity(identity_id="identity-new", person_id=None)
    assert identity_client.created == [("sub-new", "new")]


def test_create_failure_in_auth_is_an_internal_server_error_of_web() -> None:
    client = _create_client(IdentityClientStub(failure=AuthInternalServerError("CreateIdentity failed: Unhandled")))

    with pytest.raises(InternalServerError, match=r"^CreateIdentity failed: Unhandled$"):
        client.create(IdTokenClaims(subject="sub-new", username="new"))
