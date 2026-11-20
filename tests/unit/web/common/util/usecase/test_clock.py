from datetime import UTC, datetime, timedelta

import pytest

from bff_subscriptions.web.common.util.usecase.clock import get_utc_now

pytestmark = pytest.mark.unit


def test_clock_tells_the_current_time_in_utc() -> None:
    now = get_utc_now()

    assert now.tzinfo is UTC
    assert abs(datetime.now(UTC) - now) < timedelta(seconds=5)
