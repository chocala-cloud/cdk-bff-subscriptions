import pytest

from bff_subscriptions.auth.domain.port.inbound.find_identity_by_subject_port import FindIdentityBySubjectInputValue
from bff_subscriptions.auth.domain.usecase.find_identity_by_subject_use_case import FindIdentityBySubjectUseCase
from tests.support.auth.stubs import IdentityClientStub
from tests.support.factory.identity import ANA

pytestmark = pytest.mark.unit


def test_identity_is_found_by_the_idp_subject() -> None:
    use_case = FindIdentityBySubjectUseCase(identity_client=IdentityClientStub())

    assert use_case.handle(FindIdentityBySubjectInputValue(subject="sub-ana")) == ANA


def test_unknown_subject_has_no_identity() -> None:
    use_case = FindIdentityBySubjectUseCase(identity_client=IdentityClientStub())

    assert use_case.handle(FindIdentityBySubjectInputValue(subject="sub-new")) is None
