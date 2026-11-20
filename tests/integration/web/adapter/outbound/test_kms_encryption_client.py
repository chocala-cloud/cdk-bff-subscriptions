import base64
from collections.abc import Iterator

import boto3
import pytest
from moto import mock_aws

from bff_subscriptions.web.adapter.outbound.kms.kms_encryption_client import KmsEncryptionClient
from bff_subscriptions.web.domain.model.errors import InternalServerError

pytestmark = pytest.mark.integration


@pytest.fixture
def encryption_client() -> Iterator[KmsEncryptionClient]:
    with mock_aws():
        kms = boto3.client("kms", region_name="eu-west-1")
        key_arn = kms.create_key()["KeyMetadata"]["Arn"]
        yield KmsEncryptionClient(kms=kms, key_arn=key_arn)


def _seal(encryption_client: KmsEncryptionClient, *, purpose: str) -> str:
    response = encryption_client.kms.encrypt(KeyId=encryption_client.key_arn, Plaintext=b"refresh-token", EncryptionContext={"purpose": purpose})
    return base64.urlsafe_b64encode(response["CiphertextBlob"]).rstrip(b"=").decode("ascii")


def test_refresh_token_decrypts_to_what_was_encrypted(encryption_client: KmsEncryptionClient) -> None:
    assert encryption_client.decrypt_refresh_token(encryption_client.encrypt_refresh_token("refresh-token")) == "refresh-token"


def test_encrypted_value_is_cookie_safe(encryption_client: KmsEncryptionClient) -> None:
    encrypted = encryption_client.encrypt_refresh_token("refresh-token")

    assert set(encrypted) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def test_decrypts_a_value_sealed_under_the_refresh_token_purpose(encryption_client: KmsEncryptionClient) -> None:
    encrypted = _seal(encryption_client, purpose="refresh-token")

    assert encryption_client.decrypt_refresh_token(encrypted) == "refresh-token"


def test_a_value_sealed_for_another_purpose_does_not_decrypt(encryption_client: KmsEncryptionClient) -> None:
    encrypted = _seal(encryption_client, purpose="login-state")

    with pytest.raises(InternalServerError, match=r"^encrypted value cannot be decrypted$"):
        encryption_client.decrypt_refresh_token(encrypted)


def test_tampered_value_does_not_decrypt(encryption_client: KmsEncryptionClient) -> None:
    with pytest.raises(InternalServerError, match=r"^encrypted value cannot be decrypted$"):
        encryption_client.decrypt_refresh_token("bm90LWEtY2lwaGVydGV4dA")
