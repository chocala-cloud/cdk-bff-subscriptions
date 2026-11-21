import pytest

from bff_subscriptions.web.domain.model.errors import IdentityNotFoundError
from bff_subscriptions.web.domain.model.identity import Identity
from bff_subscriptions.web.domain.port.inbound.get_identity_port import GetIdentityInputValue, GetIdentityOutputValue
from bff_subscriptions.web.domain.usecase.get_identity_use_case import GetIdentityUseCase
from tests.support.web.stubs import IdentityClientStub

pytestmark = pytest.mark.unit


def _use_case(email: str | None = "ana@example.com") -> GetIdentityUseCase:
    return GetIdentityUseCase(identity_client=IdentityClientStub(by_subject={"sub-ana": Identity("identity-ana", "person-ana", email)}))


def test_identity_is_answered_with_its_person_and_its_stored_email() -> None:
    identity = _use_case().handle(GetIdentityInputValue(identity_id="identity-ana"))

    assert identity == GetIdentityOutputValue(identity_id="identity-ana", person_id="person-ana", email="ana@example.com")


def test_unknown_identity_is_not_found() -> None:
    with pytest.raises(IdentityNotFoundError, match=r"^no identity 'identity-guess'$"):
        _use_case().handle(GetIdentityInputValue(identity_id="identity-guess"))


def test_identity_without_a_stored_email_is_not_found() -> None:
    with pytest.raises(IdentityNotFoundError, match=r"^identity 'identity-ana' has no email yet$"):
        _use_case(email=None).handle(GetIdentityInputValue(identity_id="identity-ana"))
