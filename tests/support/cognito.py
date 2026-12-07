import base64
import json
from pathlib import Path
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from tests.support.containers import WIREMOCK_ENDPOINT

USER_POOL_ID = "eu-west-1_test"
CLIENT_ID = "client-1"
CLIENT_SECRET = "secret-1"  # noqa: S105 - the secret of the WireMock Secrets Manager fixtures
COGNITO_ISSUER = f"{WIREMOCK_ENDPOINT}/{USER_POOL_ID}"
CLIENT_AUTHORIZATION = "Basic " + base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
_KEY_ID = "key-1"
_ISSUED_AT = 1793178000  # 2026-10-28T09:00:00Z
_EXPIRES_AT = 4102444800  # 2100-01-01T00:00:00Z: the fixtures outlive the repo
_TESTS = Path(__file__).resolve().parents[1]
_APP_CALLBACK = "redirect_uri=https%3A%2F%2Fapp.test%2Fapi%2Fauth%2Fcallback"
_LOCAL_WEB_CALLBACK = "redirect_uri=https%3A%2F%2Flocalhost%3A3001%2Fapi%2Fauth%2Fcallback"


def _build_claims(**overrides: Any) -> dict[str, Any]:
    claims: dict[str, Any] = {
        "iss": COGNITO_ISSUER,
        "aud": CLIENT_ID,
        "sub": "sub-ana",
        "cognito:username": "ana",
        "token_use": "id",
        "email": "ana@example.com",
        "email_verified": True,
        "iat": _ISSUED_AT,
        "exp": _EXPIRES_AT,
    }
    return claims | overrides


def _build_jwks_stub(key: rsa.RSAPrivateKey) -> dict[str, Any]:
    jwk = RSAAlgorithm.to_jwk(key.public_key(), as_dict=True) | {"kid": _KEY_ID, "alg": "RS256", "use": "sig"}
    return {
        "request": {"method": "GET", "url": f"/{USER_POOL_ID}/.well-known/jwks.json"},
        "response": {"status": 200, "jsonBody": {"keys": [jwk]}},
    }


def _build_token_stub(body_patterns: list[dict[str, str]], tokens: dict[str, str]) -> dict[str, Any]:
    return {
        "request": {
            "method": "POST",
            "url": "/oauth2/token",
            "headers": {"Authorization": {"equalTo": CLIENT_AUTHORIZATION}},
            "bodyPatterns": body_patterns,
        },
        "response": {"status": 200, "jsonBody": tokens | {"access_token": "access", "token_type": "Bearer", "expires_in": 3600}},
    }


def _write(path: Path, content: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, indent=2) + "\n")


def sign_fixtures() -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    def sign(**overrides: Any) -> str:
        claims = {name: value for name, value in _build_claims(**overrides).items() if value is not None}
        return jwt.encode(claims, key, algorithm="RS256", headers={"kid": _KEY_ID})

    for layer in ("integration", "functional"):
        _write(_TESTS / layer / "fixtures" / "wiremock" / "cognito" / "jwks.json", _build_jwks_stub(key))

    _write(
        _TESTS / "integration" / "fixtures" / "cognito" / "id_tokens.json",
        {
            "valid": sign(),
            "email_unverified": sign(email_verified=False),
            "email_verified_as_a_string": sign(email_verified="true"),
            "other_audience": sign(aud="another-client"),
            "other_issuer": sign(iss="https://evil.test"),
            "expired": sign(exp=1),
            "access_token": sign(token_use="access"),
            "without_cognito_username": sign(**{"cognito:username": None}),
            "without_email": sign(email=None),
            "without_email_verified": sign(email_verified=None),
        },
    )

    stubs = _TESTS / "functional" / "fixtures" / "wiremock" / "cognito"
    code_exchange = [
        {"contains": "grant_type=authorization_code"},
        {"contains": "code=code-1"},
        {"matches": ".*code_verifier=[A-Za-z0-9_-]{43,128}.*"},
    ]
    _write(
        stubs / "token_code_ana.json",
        _build_token_stub([*code_exchange, {"contains": _APP_CALLBACK}], {"id_token": sign(), "refresh_token": "refresh-1"}),
    )
    _write(
        stubs / "token_code_ana_from_the_local_web.json",
        _build_token_stub([*code_exchange, {"contains": _LOCAL_WEB_CALLBACK}], {"id_token": sign(), "refresh_token": "refresh-1"}),
    )
    refresh = [{"contains": "grant_type=refresh_token"}, {"contains": "refresh_token=refresh-1"}]
    _write(stubs / "token_refresh_ana.json", _build_token_stub(refresh, {"id_token": sign()}))
    _write(stubs / "token_refresh_ana_with_a_new_email.json", _build_token_stub(refresh, {"id_token": sign(email="ana@new.example")}))


if __name__ == "__main__":
    sign_fixtures()
