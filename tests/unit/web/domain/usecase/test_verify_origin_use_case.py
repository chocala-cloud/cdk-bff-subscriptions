import pytest

from bff_subscriptions.web.domain.model.errors import OriginRejectedError
from bff_subscriptions.web.domain.model.origin_verify import OriginCheck, OriginVerifyMode
from bff_subscriptions.web.domain.port.inbound.verify_origin_port import VerifyOriginInputValue
from bff_subscriptions.web.domain.usecase.verify_origin_use_case import VerifyOriginUseCase
from tests.support.web.stubs import OriginSecretClientStub

pytestmark = pytest.mark.unit


def _verify(mode: OriginVerifyMode, origin_header: str | None, client: OriginSecretClientStub | None = None) -> OriginCheck:
    use_case = VerifyOriginUseCase(origin_secret_client=client or OriginSecretClientStub(), mode=mode)
    return use_case.handle(VerifyOriginInputValue(origin_header=origin_header))


def test_origin_is_not_checked_and_the_secret_not_read_when_the_mode_is_off() -> None:
    client = OriginSecretClientStub()

    origin_check = _verify(OriginVerifyMode.OFF, "forged", client)

    assert (origin_check, client.reads) == (OriginCheck.SKIPPED, 0)


@pytest.mark.parametrize("mode", [OriginVerifyMode.INSERT, OriginVerifyMode.ENFORCE])
def test_origin_header_equal_to_the_current_secret_is_verified(mode: OriginVerifyMode) -> None:
    assert _verify(mode, "origin-secret-current") is OriginCheck.VERIFIED


def test_origin_header_equal_to_the_previous_secret_is_verified_during_a_rotation() -> None:
    client = OriginSecretClientStub(secrets=("origin-secret-current", "origin-secret-previous"))

    assert _verify(OriginVerifyMode.ENFORCE, "origin-secret-previous", client) is OriginCheck.VERIFIED


@pytest.mark.parametrize(
    ("origin_header", "expected"),
    [(None, OriginCheck.MISSING), ("", OriginCheck.MISSING), ("forged", OriginCheck.MISMATCH), ("señal", OriginCheck.MISMATCH)],
    ids=["missing", "empty", "wrong", "non-ascii"],
)
def test_insert_lets_a_missing_or_wrong_origin_header_through(origin_header: str | None, expected: OriginCheck) -> None:
    assert _verify(OriginVerifyMode.INSERT, origin_header) is expected


@pytest.mark.parametrize(
    ("origin_header", "match"),
    [(None, "^missing$"), ("forged", "^mismatch$"), ("señal", "^mismatch$")],
    ids=["missing", "wrong", "non-ascii"],
)
def test_enforce_rejects_a_missing_or_wrong_origin_header(origin_header: str | None, match: str) -> None:
    with pytest.raises(OriginRejectedError, match=match):
        _verify(OriginVerifyMode.ENFORCE, origin_header)


def test_missing_origin_header_never_reads_the_secret() -> None:
    client = OriginSecretClientStub()

    _verify(OriginVerifyMode.INSERT, None, client)

    assert client.reads == 0
