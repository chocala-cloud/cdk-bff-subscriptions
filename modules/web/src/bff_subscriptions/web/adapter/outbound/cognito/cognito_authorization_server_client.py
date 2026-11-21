from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.identity import IdTokenClaims
from bff_subscriptions.web.domain.model.login_screen import LoginScreen
from bff_subscriptions.web.domain.model.token import TokenSet
from bff_subscriptions.web.domain.port.outbound.authorization_server_client import AuthorizationServerClient


@dataclass(frozen=True, slots=True)
class CognitoAuthorizationServerClient(AuthorizationServerClient):
    domain: str
    client_id: str
    redirect_uri: str
    logout_uri: str | None = None
    http: httpx.Client | None = None
    read_client_secret: Callable[[], str] | None = None
    jwks_client: jwt.PyJWKClient | None = None
    issuer: str | None = None

    def build_authorization_url(self, state: str, code_challenge: str, screen: LoginScreen) -> str:
        path = "signup" if screen is LoginScreen.SIGN_UP else "oauth2/authorize"
        query = urlencode(
            {
                "response_type": "code",
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "scope": "openid email",
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
            }
        )
        return f"https://{self.domain}/{path}?{query}"

    def build_logout_url(self) -> str:
        if self.logout_uri is None:
            raise InternalServerError("authorization server client was built without a logout uri")
        query = urlencode({"client_id": self.client_id, "logout_uri": self.logout_uri})
        return f"https://{self.domain}/logout?{query}"

    def exchange_code(self, code: str, code_verifier: str) -> TokenSet:
        tokens = self._request_tokens(
            {"grant_type": "authorization_code", "code": code, "redirect_uri": self.redirect_uri, "code_verifier": code_verifier}
        )
        return TokenSet(id_token=tokens["id_token"], refresh_token=tokens["refresh_token"])

    def refresh(self, refresh_token: str) -> TokenSet:
        tokens = self._request_tokens({"grant_type": "refresh_token", "refresh_token": refresh_token})
        # Without refresh-token rotation Cognito sends no refresh_token: keep the one we have
        return TokenSet(id_token=tokens["id_token"], refresh_token=tokens.get("refresh_token", refresh_token))

    def get_token_claims(self, id_token: str) -> IdTokenClaims:
        if self.jwks_client is None or self.issuer is None:
            raise InternalServerError("authorization server client was built without the ID token keys")
        signing_key = self.jwks_client.get_signing_key_from_jwt(id_token)
        claims = jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=self.client_id,
            issuer=self.issuer,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "token_use", "cognito:username", "email", "email_verified"]},
        )
        if claims["token_use"] != "id":  # noqa: S105  # a claim value, not a secret
            raise jwt.InvalidTokenError("not an ID token")
        return IdTokenClaims(
            subject=claims["sub"],
            username=claims["cognito:username"],
            email=claims["email"],
            email_verified=claims["email_verified"] is True,
        )

    def _request_tokens(self, form: dict[str, str]) -> dict[str, Any]:
        if self.http is None or self.read_client_secret is None:
            raise InternalServerError("authorization server client was built without the token endpoint")
        response = self.http.post(
            f"https://{self.domain}/oauth2/token",
            data={"client_id": self.client_id, **form},
            auth=(self.client_id, self.read_client_secret()),
        )
        if response.status_code == httpx.codes.BAD_REQUEST and response.json().get("error") == "invalid_grant":
            raise InternalServerError("Cognito answered invalid_grant")
        response.raise_for_status()
        tokens: dict[str, Any] = response.json()
        return tokens
