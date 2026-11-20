from typing import Protocol

from bff_subscriptions.web.domain.model.login_state import LoginState


class LoginStateEncryptionClient(Protocol):
    def encrypt_login_state(self, login_state: LoginState) -> str: ...

    def decrypt_login_state(self, encrypted: str) -> LoginState: ...
