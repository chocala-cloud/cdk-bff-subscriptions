from dataclasses import replace
from datetime import timedelta

import pytest

from bff_subscriptions.web.domain.service.session_service import SessionService
from tests.support.factory.session import NOW, create_session

pytestmark = pytest.mark.unit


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
