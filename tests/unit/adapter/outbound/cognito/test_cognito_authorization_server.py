import pytest

from bff_subscriptions.adapter.outbound.cognito.cognito_authorization_server import CognitoAuthorizationServer

pytestmark = pytest.mark.unit

_SERVER = CognitoAuthorizationServer(
    domain="auth.dev.chocala.cloud",
    client_id="client-1",
    redirect_uri="https://app.dev.chocala.cloud/api/auth/callback",
    logout_uri="https://dev.chocala.cloud",
)


def test_authorization_url_asks_for_a_pkce_code_with_openid_and_email() -> None:
    assert _SERVER.build_authorization_url("state-1", "challenge-1") == (
        "https://auth.dev.chocala.cloud/oauth2/authorize?response_type=code&client_id=client-1"
        "&redirect_uri=https%3A%2F%2Fapp.dev.chocala.cloud%2Fapi%2Fauth%2Fcallback&scope=openid+email"
        "&state=state-1&code_challenge=challenge-1&code_challenge_method=S256"
    )


def test_logout_url_returns_to_the_landing() -> None:
    assert _SERVER.build_logout_url() == "https://auth.dev.chocala.cloud/logout?client_id=client-1&logout_uri=https%3A%2F%2Fdev.chocala.cloud"
