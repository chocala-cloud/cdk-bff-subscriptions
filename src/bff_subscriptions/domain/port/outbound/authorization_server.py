from typing import Protocol


class AuthorizationServer(Protocol):
    def build_authorization_url(self, state: str, code_challenge: str) -> str: ...

    def build_logout_url(self) -> str: ...
