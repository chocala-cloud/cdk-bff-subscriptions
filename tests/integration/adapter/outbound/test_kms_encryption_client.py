from collections.abc import Iterator

import boto3
import pytest
from moto import mock_aws

from bff_subscriptions.adapter.outbound.kms.kms_encryption_client import KmsEncryptionClient
from bff_subscriptions.domain.model.login_state import LoginState
from bff_subscriptions.domain.port.outbound.encryption_client import DecryptionError
from tests.support.stubs import NOW

pytestmark = pytest.mark.integration

_LOGIN_STATE = LoginState(state="state-1", code_verifier="verifier-1", return_to="/invite/abc", issued_at=NOW)


@pytest.fixture
def encryption_client() -> Iterator[KmsEncryptionClient]:
    with mock_aws():
        kms = boto3.client("kms", region_name="eu-west-1")
        key_arn = kms.create_key()["KeyMetadata"]["Arn"]
        yield KmsEncryptionClient(kms=kms, key_arn=key_arn)


def test_login_state_decrypts_to_what_was_encrypted(encryption_client: KmsEncryptionClient) -> None:
    assert encryption_client.decrypt_login_state(encryption_client.encrypt_login_state(_LOGIN_STATE)) == _LOGIN_STATE


def test_refresh_token_decrypts_to_what_was_encrypted(encryption_client: KmsEncryptionClient) -> None:
    assert encryption_client.decrypt_refresh_token(encryption_client.encrypt_refresh_token("refresh-token")) == "refresh-token"


def test_encrypted_value_is_cookie_safe(encryption_client: KmsEncryptionClient) -> None:
    encrypted = encryption_client.encrypt_login_state(_LOGIN_STATE)

    assert set(encrypted) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def test_login_ciphertext_does_not_decrypt_as_a_refresh_token(encryption_client: KmsEncryptionClient) -> None:
    encrypted = encryption_client.encrypt_login_state(_LOGIN_STATE)

    with pytest.raises(DecryptionError, match=r"^encrypted value cannot be decrypted$"):
        encryption_client.decrypt_refresh_token(encrypted)


def test_tampered_value_does_not_decrypt(encryption_client: KmsEncryptionClient) -> None:
    with pytest.raises(DecryptionError, match=r"^encrypted value cannot be decrypted$"):
        encryption_client.decrypt_login_state("bm90LWEtY2lwaGVydGV4dA")
