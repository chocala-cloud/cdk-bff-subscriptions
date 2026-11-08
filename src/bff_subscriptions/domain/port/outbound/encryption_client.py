from typing import Protocol

from bff_subscriptions.domain.model.login_state import LoginState


class DecryptionError(Exception):
    pass


class EncryptionClient(Protocol):
    def encrypt_login_state(self, login_state: LoginState) -> str: ...

    def decrypt_login_state(self, encrypted: str) -> LoginState: ...

    def encrypt_refresh_token(self, refresh_token: str) -> str: ...

    def decrypt_refresh_token(self, encrypted: str) -> str: ...
