from dataclasses import replace

import pytest

from bff_subscriptions.auth.domain.model.errors import InternalServerError
from bff_subscriptions.auth.domain.port.inbound.update_identity_email_port import UpdateIdentityEmailInputValue
from bff_subscriptions.auth.domain.usecase.update_identity_email_use_case import UpdateIdentityEmailUseCase
from tests.support.auth.stubs import IdentityClientStub
from tests.support.factory.identity import ANA, LEO

pytestmark = pytest.mark.unit


def test_identity_found_by_subject_gets_the_new_email_and_keeps_everything_else() -> None:
    identity_client = IdentityClientStub()

    UpdateIdentityEmailUseCase(identity_client=identity_client).handle(
        UpdateIdentityEmailInputValue(subject="sub-ana", email="ana@new.example", email_verified=False)
    )

    assert identity_client.updated == [replace(ANA, email="ana@new.example", email_verified=False)]


def test_identity_without_a_stored_email_gets_its_first_one() -> None:
    identity_client = IdentityClientStub()

    UpdateIdentityEmailUseCase(identity_client=identity_client).handle(
        UpdateIdentityEmailInputValue(subject="sub-leo", email="leo@example.com", email_verified=True)
    )

    assert identity_client.updated == [replace(LEO, email="leo@example.com", email_verified=True)]


def test_unknown_subject_is_an_internal_server_error_and_updates_nothing() -> None:
    identity_client = IdentityClientStub()

    with pytest.raises(InternalServerError, match=r"^no identity of 'sub-new' to update the email of$"):
        UpdateIdentityEmailUseCase(identity_client=identity_client).handle(
            UpdateIdentityEmailInputValue(subject="sub-new", email="new@example.com", email_verified=True)
        )

    assert identity_client.updated == []
