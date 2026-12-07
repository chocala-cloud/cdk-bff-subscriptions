import pytest

from bff_subscriptions.auth.domain.port.inbound.get_identity_port import GetIdentityInputValue
from bff_subscriptions.auth.domain.usecase.get_identity_use_case import GetIdentityUseCase
from tests.support.auth.stubs import IdentityClientStub
from tests.support.factory.identity import LEO

pytestmark = pytest.mark.unit


def test_identity_is_found_by_its_id() -> None:
    use_case = GetIdentityUseCase(identity_client=IdentityClientStub())

    assert use_case.handle(GetIdentityInputValue(identity_id="identity-leo")) == LEO


def test_unknown_identity_id_has_no_identity() -> None:
    use_case = GetIdentityUseCase(identity_client=IdentityClientStub())

    assert use_case.handle(GetIdentityInputValue(identity_id="identity-guess")) is None
