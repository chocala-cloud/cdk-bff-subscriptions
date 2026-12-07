from typing import Any

import pytest

from bff_subscriptions.web.domain.model.origin_verify import OriginCheck
from bff_subscriptions.web.domain.port.inbound.verify_origin_port import VerifyOriginInputValue
from bff_subscriptions.web.lambdas import origin_authorizer_function
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHORIZATION_ORIGIN_FUNCTION, create_lambda_context
from tests.support.web.stubs import VerifyOriginPortStub

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHORIZATION_ORIGIN_FUNCTION)


def _wire(monkeypatch: pytest.MonkeyPatch, port: VerifyOriginPortStub) -> VerifyOriginPortStub:
    monkeypatch.setattr(origin_authorizer_function, "_build_verify_origin_port", lambda: port)
    return port


def _authorize() -> dict[str, Any]:
    response: dict[str, Any] = origin_authorizer_function.handler(load_event("integration", "api_gateway_authorizer_v2_origin"), _CONTEXT)
    return response


def _read_warnings(caplog: pytest.LogCaptureFixture) -> list[tuple[str, str]]:
    return [(record.getMessage(), vars(record)["originCheck"]) for record in caplog.records if record.levelname == "WARNING"]


def test_authorizer_passes_the_origin_header_to_the_port(monkeypatch: pytest.MonkeyPatch) -> None:
    port = _wire(monkeypatch, VerifyOriginPortStub())

    _authorize()

    assert port.received == [VerifyOriginInputValue(origin_header="origin-secret-current")]


def test_verified_origin_is_allowed_without_a_context(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    _wire(monkeypatch, VerifyOriginPortStub())

    response = _authorize()

    assert (response, _read_warnings(caplog)) == (load_response("integration", "authorizer_allowed_without_context"), [])


def test_rejected_origin_is_forbidden_and_logged(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    _wire(monkeypatch, VerifyOriginPortStub(rejected=True))

    response = _authorize()

    assert response == load_response("integration", "authorizer_forbidden")
    assert _read_warnings(caplog) == [("Origin header rejected", "mismatch")]


@pytest.mark.parametrize("check", [OriginCheck.MISSING, OriginCheck.MISMATCH])
def test_origin_let_through_is_allowed_and_logged(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, check: OriginCheck) -> None:
    _wire(monkeypatch, VerifyOriginPortStub(check=check))

    response = _authorize()

    assert response == load_response("integration", "authorizer_allowed_without_context")
    assert _read_warnings(caplog) == [("Origin header let through", check.value)]
