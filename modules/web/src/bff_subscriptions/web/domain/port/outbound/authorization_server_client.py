from typing import Protocol

from bff_subscriptions.web.domain.model.identity import IdTokenClaims
from bff_subscriptions.web.domain.model.login_screen import LoginScreen
from bff_subscriptions.web.domain.model.token import TokenSet


class AuthorizationServerClient(Protocol):
    def build_authorization_url(self, state: str, code_challenge: str, screen: LoginScreen) -> str: ...

    def build_logout_url(self) -> str: ...

    def exchange_code(self, code: str, code_verifier: str) -> TokenSet: ...

    def refresh(self, refresh_token: str) -> TokenSet: ...

    def get_token_claims(self, id_token: str) -> IdTokenClaims: ...
