import base64
import json
import secrets
from collections.abc import Callable
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from bff_subscriptions.web.common.util.adapter.timestamps import parse_timestamp, to_timestamp
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.login_state import LoginState
from bff_subscriptions.web.domain.port.outbound.login_state_encryption_client import LoginStateEncryptionClient

_LOGIN_STATE = b"login-state"
_KEY_BYTES = 32
_NONCE_BYTES = 12


@dataclass(frozen=True, slots=True)
class AesGcmLoginStateEncryptionClient(LoginStateEncryptionClient):
    read_secret: Callable[[], str]

    def encrypt_login_state(self, login_state: LoginState) -> str:
        fields = {
            "state": login_state.state,
            "codeVerifier": login_state.code_verifier,
            "returnTo": login_state.return_to,
            "redirectUri": login_state.redirect_uri,
            "issuedAt": to_timestamp(login_state.issued_at),
        }
        nonce = secrets.token_bytes(_NONCE_BYTES)
        ciphertext = self._build_cipher().encrypt(nonce, json.dumps(fields).encode(), _LOGIN_STATE)
        return base64.urlsafe_b64encode(nonce + ciphertext).rstrip(b"=").decode("ascii")

    def decrypt_login_state(self, encrypted: str) -> LoginState:
        try:
            sealed = base64.urlsafe_b64decode(encrypted + "=" * (-len(encrypted) % 4))
            plaintext = self._build_cipher().decrypt(sealed[:_NONCE_BYTES], sealed[_NONCE_BYTES:], _LOGIN_STATE)
        except (ValueError, InvalidTag) as error:
            raise InternalServerError("encrypted value cannot be decrypted") from error
        fields = json.loads(plaintext)
        return LoginState(
            state=fields["state"],
            code_verifier=fields["codeVerifier"],
            return_to=fields["returnTo"],
            redirect_uri=fields["redirectUri"],
            issued_at=parse_timestamp(fields["issuedAt"]),
        )

    def _build_cipher(self) -> AESGCM:
        key = HKDF(algorithm=SHA256(), length=_KEY_BYTES, salt=None, info=_LOGIN_STATE).derive(self.read_secret().encode())
        return AESGCM(key)
