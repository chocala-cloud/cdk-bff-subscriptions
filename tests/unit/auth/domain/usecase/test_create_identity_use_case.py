import pytest

from bff_subscriptions.auth.domain.model.identity import Identity
from bff_subscriptions.auth.domain.port.inbound.create_identity_port import CreateIdentityInputValue
from bff_subscriptions.auth.domain.usecase.create_identity_use_case import CreateIdentityUseCase
from tests.support.auth.stubs import IdentityClientStub

pytestmark = pytest.mark.unit


def test_identity_is_created_from_the_idp_subject_and_the_username() -> None:
    identity_client = IdentityClientStub()

    identity = CreateIdentityUseCase(identity_client=identity_client).handle(
        CreateIdentityInputValue(subject="sub-new", username="new", email="new@example.com", email_verified=False)
    )

    assert identity == Identity(identity_id="identity-new", subject="sub-new", person_id=None, email="new@example.com", email_verified=False)
    assert identity_client.created == [("sub-new", "new", "new@example.com", False)]
