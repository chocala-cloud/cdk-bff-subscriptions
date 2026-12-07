from collections.abc import Callable

import pytest

from bff_subscriptions.web.lambdas import auth_function
from tests.support.expected import to_json_response
from tests.support.fixtures import load_event, load_response
from tests.support.lambda_context import AUTHENTICATION_FUNCTION, create_lambda_context
from tests.support.web.stubs import (
    CompleteLoginPortStub,
    GetIdentityPortStub,
    GetSessionPortStub,
    LogoutPortStub,
    RefreshSessionPortStub,
    StartLoginPortStub,
)

pytestmark = pytest.mark.integration

_CONTEXT = create_lambda_context(AUTHENTICATION_FUNCTION)
_PORTS: dict[str, Callable[[], object]] = {
    "_build_start_login_port": StartLoginPortStub,
    "_build_complete_login_port": CompleteLoginPortStub,
    "_build_get_session_port": GetSessionPortStub,
    "_build_refresh_session_port": RefreshSessionPortStub,
    "_build_logout_port": LogoutPortStub,
    "_build_get_identity_port": GetIdentityPortStub,
}


def _record_build(built: list[str], builder_name: str, create_port: Callable[[], object]) -> Callable[[], object]:
    def build() -> object:
        built.append(builder_name)
        return create_port()

    return build


def _wire_every_port(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    built: list[str] = []
    for builder_name, create_port in _PORTS.items():
        monkeypatch.setattr(auth_function, builder_name, _record_build(built, builder_name, create_port))
    return built


@pytest.mark.parametrize(
    ("event_name", "builder_name"),
    [
        ("http_api_v2_auth_login", "_build_start_login_port"),
        ("http_api_v2_auth_callback", "_build_complete_login_port"),
        ("http_api_v2_auth_session", "_build_get_session_port"),
        ("http_api_v2_auth_refresh", "_build_refresh_session_port"),
        ("http_api_v2_auth_logout", "_build_logout_port"),
        ("http_api_v2_auth_identities_me", "_build_get_identity_port"),
    ],
    ids=["login", "callback", "session", "refresh", "logout", "identities-me"],
)
def test_each_route_builds_only_its_own_port(monkeypatch: pytest.MonkeyPatch, event_name: str, builder_name: str) -> None:
    built = _wire_every_port(monkeypatch)

    auth_function.handler(load_event("integration", event_name), _CONTEXT)

    assert built == [builder_name]


@pytest.mark.parametrize(
    "event_name",
    ["http_api_v2_auth_unknown_path", "http_api_v2_auth_logout_with_get", "http_api_v2_auth_identities_me_with_post"],
    ids=["unknown-path", "wrong-method", "wrong-method-on-identity"],
)
def test_a_request_outside_the_six_routes_is_not_found_and_builds_nothing(monkeypatch: pytest.MonkeyPatch, event_name: str) -> None:
    built = _wire_every_port(monkeypatch)

    response = to_json_response(auth_function.handler(load_event("integration", event_name), _CONTEXT))

    assert (response, built) == (load_response("integration", "auth_route_404"), [])
