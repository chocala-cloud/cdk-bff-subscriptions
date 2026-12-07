import base64

import pytest

from bff_subscriptions.web.adapter.outbound.aesgcm.aes_gcm_login_state_encryption_client import AesGcmLoginStateEncryptionClient
from bff_subscriptions.web.domain.model.errors import InternalServerError
from bff_subscriptions.web.domain.model.login_state import LoginState
from tests.support.factory.session import NOW

pytestmark = pytest.mark.integration

_SECRET = "login-state-secret-1"  # noqa: S105  # a test value, not a real secret
_LOGIN_STATE = LoginState(
    state="state-1", code_verifier="verifier-1", return_to="/invite/abc", redirect_uri="https://localhost:3001/api/auth/callback", issued_at=NOW
)
# Sealed once with _SECRET: pins the key derivation, the nonce size and the associated data
_SEALED = (
    "msEo_h7waraOhVHgCw0D7j8j1aScq6pGpmQdANZ6uQHrhQobvCXqhobHCU6OVa9cvbiasWASy85CWDe_HNU6WTRiMTFmJRMJVPLY4Fi02y8IUIpR"
    "st9X0MumjdXGX8fcz9gfjUB1O593qT8XzU6ZG3wcPd9Jw20BnhctpVGRdlQZYDK4t0YcpIkBuYWSfN6YCJixEfFQCth4a2It1sUb6feKpaFY728AoNaON2gDugXPodGhyONZnSNVKDfOHbHFzhdVAGt7UXSV2xFA"
)


def _client(secret: str = _SECRET) -> AesGcmLoginStateEncryptionClient:
    return AesGcmLoginStateEncryptionClient(read_secret=lambda: secret)


def test_login_state_decrypts_to_what_was_encrypted() -> None:
    client = _client()

    assert client.decrypt_login_state(client.encrypt_login_state(_LOGIN_STATE)) == _LOGIN_STATE


def test_decrypts_a_cookie_sealed_by_another_container() -> None:
    assert _client().decrypt_login_state(_SEALED) == _LOGIN_STATE


def test_encrypted_value_is_cookie_safe() -> None:
    encrypted = _client().encrypt_login_state(_LOGIN_STATE)

    assert set(encrypted) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def test_each_encryption_draws_a_new_nonce() -> None:
    client = _client()

    assert client.encrypt_login_state(_LOGIN_STATE) != client.encrypt_login_state(_LOGIN_STATE)


def test_code_verifier_cannot_be_read_from_the_cookie() -> None:
    encrypted = _client().encrypt_login_state(_LOGIN_STATE)

    sealed = base64.urlsafe_b64decode(encrypted + "=" * (-len(encrypted) % 4))

    assert b"verifier-1" not in sealed


def test_another_secret_cannot_decrypt() -> None:
    with pytest.raises(InternalServerError, match=r"^encrypted value cannot be decrypted$"):
        _client("another-secret").decrypt_login_state(_SEALED)


def test_a_changed_character_does_not_decrypt() -> None:
    changed = "B" if _SEALED[20] == "A" else "A"
    tampered = _SEALED[:20] + changed + _SEALED[21:]

    with pytest.raises(InternalServerError, match=r"^encrypted value cannot be decrypted$"):
        _client().decrypt_login_state(tampered)


@pytest.mark.parametrize("encrypted", ["", "%%%", "bm90LWEtY2lwaGVydGV4dA"], ids=["empty", "not-base64", "too-short"])
def test_malformed_value_does_not_decrypt(encrypted: str) -> None:
    with pytest.raises(InternalServerError, match=r"^encrypted value cannot be decrypted$"):
        _client().decrypt_login_state(encrypted)
