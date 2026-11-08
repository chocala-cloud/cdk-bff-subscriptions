from dataclasses import replace
from datetime import timedelta

import pytest

from bff_subscriptions.domain.service.session_service import SessionService
from tests.support.stubs import NOW, create_session

pytestmark = pytest.mark.unit


def test_session_ids_carry_256_random_bits() -> None:
    first, second = SessionService().create_id(), SessionService().create_id()

    assert (len(first), first != second) == (43, True)


def test_session_id_is_stored_as_its_sha256() -> None:
    assert SessionService().hash_id("session-1") == "84097828fc31a8c8d29210df48901a85de7fd013f686b17be77d1be29cb7a98b"


@pytest.mark.parametrize(
    ("elapsed", "valid"),
    [(timedelta(days=7) - timedelta(milliseconds=1), True), (timedelta(days=7), False)],
    ids=["just-before-idle-timeout", "at-idle-timeout"],
)
def test_session_is_invalid_after_seven_idle_days(elapsed: timedelta, valid: bool) -> None:
    assert SessionService().is_valid(create_session(), NOW + elapsed) is valid


def test_session_is_invalid_at_its_absolute_expiry() -> None:
    active_session = replace(create_session(), last_seen_at=NOW + timedelta(days=29))

    assert SessionService().is_valid(active_session, NOW + timedelta(days=30) - timedelta(milliseconds=1))
    assert not SessionService().is_valid(active_session, NOW + timedelta(days=30))
