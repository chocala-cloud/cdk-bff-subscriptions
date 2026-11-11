from typing import Protocol


class EncryptionClient(Protocol):
    def encrypt_refresh_token(self, refresh_token: str) -> str: ...

    def decrypt_refresh_token(self, encrypted: str) -> str: ...
