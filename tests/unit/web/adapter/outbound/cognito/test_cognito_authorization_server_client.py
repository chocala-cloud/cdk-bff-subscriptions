from collections.abc import Callable
from dataclasses import replace

import pytest

from bff_subscriptions.web.adapter.outbound.cognito.cognito_authorization_server_client import CognitoAuthorizationServerClient
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.login_screen import LoginScreen

pytestmark = pytest.mark.unit

_URLS_ONLY = CognitoAuthorizationServerClient(
    domain="auth.dev.chocala.cloud",
    client_id="client-1",
    redirect_uri="https://app.dev.chocala.cloud/api/auth/callback",
    logout_uri="https://dev.chocala.cloud",
)


def test_authorization_url_asks_for_a_pkce_code_with_openid_and_email() -> None:
    assert _URLS_ONLY.build_authorization_url("state-1", "challenge-1", LoginScreen.SIGN_IN) == (
        "https://auth.dev.chocala.cloud/oauth2/authorize?response_type=code&client_id=client-1"
        "&redirect_uri=https%3A%2F%2Fapp.dev.chocala.cloud%2Fapi%2Fauth%2Fcallback&scope=openid+email"
        "&state=state-1&code_challenge=challenge-1&code_challenge_method=S256"
    )


def test_sign_up_url_opens_cognito_sign_up_with_the_same_pkce_request() -> None:
    assert _URLS_ONLY.build_authorization_url("state-1", "challenge-1", LoginScreen.SIGN_UP) == (
        "https://auth.dev.chocala.cloud/signup?response_type=code&client_id=client-1"
        "&redirect_uri=https%3A%2F%2Fapp.dev.chocala.cloud%2Fapi%2Fauth%2Fcallback&scope=openid+email"
        "&state=state-1&code_challenge=challenge-1&code_challenge_method=S256"
    )


def test_logout_url_returns_to_the_landing() -> None:
    assert _URLS_ONLY.build_logout_url() == "https://auth.dev.chocala.cloud/logout?client_id=client-1&logout_uri=https%3A%2F%2Fdev.chocala.cloud"


def test_logout_url_needs_a_logout_uri() -> None:
    with pytest.raises(InternalServerError, match=r"^authorization server client was built without a logout uri$"):
        replace(_URLS_ONLY, logout_uri=None).build_logout_url()


@pytest.mark.parametrize(
    "call",
    [lambda client: client.exchange_code("code-1", "verifier-1"), lambda client: client.refresh("refresh-1")],
    ids=["exchange", "refresh"],
)
def test_token_calls_need_the_token_endpoint(call: Callable[[CognitoAuthorizationServerClient], object]) -> None:
    with pytest.raises(InternalServerError, match=r"^authorization server client was built without the token endpoint$"):
        call(_URLS_ONLY)


def test_getting_token_claims_needs_the_id_token_keys() -> None:
    with pytest.raises(InternalServerError, match=r"^authorization server client was built without the ID token keys$"):
        _URLS_ONLY.get_token_claims("id-token")
