import pytest

from bff_subscriptions.web.domain.model.origin_verify import OriginVerifyMode

pytestmark = pytest.mark.unit


def test_origin_verify_mode_rejects_a_value_the_platform_never_publishes() -> None:
    with pytest.raises(ValueError, match="'on' is not a valid OriginVerifyMode"):
        OriginVerifyMode("on")
