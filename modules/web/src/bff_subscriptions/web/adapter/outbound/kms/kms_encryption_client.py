import base64
from dataclasses import dataclass
from typing import TYPE_CHECKING

from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.port.outbound.encryption_client import EncryptionClient

if TYPE_CHECKING:
    from mypy_boto3_kms.client import KMSClient

_REFRESH_TOKEN = "refresh-token"  # noqa: S105  # an encryption-context label, not a secret


@dataclass(frozen=True, slots=True)
class KmsEncryptionClient(EncryptionClient):
    kms: KMSClient
    key_arn: str

    def encrypt_refresh_token(self, refresh_token: str) -> str:
        return self._encrypt(refresh_token.encode(), _REFRESH_TOKEN)

    def decrypt_refresh_token(self, encrypted: str) -> str:
        return self._decrypt(encrypted, _REFRESH_TOKEN).decode()

    def _encrypt(self, plaintext: bytes, purpose: str) -> str:
        response = self.kms.encrypt(KeyId=self.key_arn, Plaintext=plaintext, EncryptionContext={"purpose": purpose})
        return base64.urlsafe_b64encode(response["CiphertextBlob"]).rstrip(b"=").decode("ascii")

    def _decrypt(self, encrypted: str, purpose: str) -> bytes:
        try:
            ciphertext = base64.urlsafe_b64decode(encrypted + "=" * (-len(encrypted) % 4))
            response = self.kms.decrypt(KeyId=self.key_arn, CiphertextBlob=ciphertext, EncryptionContext={"purpose": purpose})
        except (ValueError, self.kms.exceptions.InvalidCiphertextException) as error:
            raise InternalServerError("encrypted value cannot be decrypted") from error
        return response["Plaintext"]
