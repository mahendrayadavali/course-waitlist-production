"""Token verification tests using a locally generated RSA key and a fake JWKS client.

These exercise the real verification path in app/auth.py (signature, issuer, expiry, token type,
app client) rather than overriding it, which the API tests do.
"""
import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app import auth

ISSUER = "https://cognito-idp.test-region.amazonaws.com/pool-1"
CLIENT_ID = "client-123"


def _pem_pair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    public = key.public_key()
    return private, public


PRIVATE_KEY, PUBLIC_KEY = _pem_pair()
OTHER_PRIVATE_KEY, _ = _pem_pair()


class FakeJWKS:
    def get_signing_key_from_jwt(self, _token):
        return SimpleNamespace(key=PUBLIC_KEY)


@pytest.fixture(autouse=True)
def configured_auth(monkeypatch):
    monkeypatch.setattr(auth, "get_settings", lambda: SimpleNamespace(
        auth_required=True, cognito_issuer=ISSUER, cognito_audience=CLIENT_ID))
    monkeypatch.setattr(auth, "_jwks_client", lambda _issuer: FakeJWKS())


def _claims(**overrides):
    claims = {
        "iss": ISSUER, "sub": "learner-1", "client_id": CLIENT_ID, "token_use": "access",
        "cognito:groups": [], "exp": int(time.time()) + 300,
    }
    claims.update(overrides)
    return claims


def _token(key=PRIVATE_KEY, **overrides):
    return jwt.encode(_claims(**overrides), key, algorithm="RS256")


def _principal(token):
    return auth.current_principal(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token))


def _assert_rejected(token):
    with pytest.raises(HTTPException) as exc:
        _principal(token)
    assert exc.value.status_code == 401


def test_valid_access_token_is_accepted():
    principal = _principal(_token())
    assert principal["sub"] == "learner-1"


def test_missing_credentials_are_rejected():
    with pytest.raises(HTTPException) as exc:
        auth.current_principal(None)
    assert exc.value.status_code == 401


def test_wrong_signing_key_is_rejected():
    _assert_rejected(_token(key=OTHER_PRIVATE_KEY))


def test_wrong_issuer_is_rejected():
    _assert_rejected(_token(iss="https://evil.example.com/pool"))


def test_expired_token_is_rejected():
    _assert_rejected(_token(exp=int(time.time()) - 60))


def test_id_token_is_rejected():
    _assert_rejected(_token(token_use="id"))


def test_token_from_another_app_client_is_rejected():
    _assert_rejected(_token(client_id="some-other-app"))


def test_admin_group_grants_admin_and_learner_group_does_not():
    admin = {"cognito:groups": ["Admins"]}
    assert auth.is_admin(admin)
    assert auth.require_admin(admin) == admin
    assert not auth.is_admin({"cognito:groups": ["Learners"]})
    # Only the exact group name from Terraform counts; look-alike groups grant nothing.
    assert not auth.is_admin({"cognito:groups": ["admin"]})
    with pytest.raises(HTTPException) as exc:
        auth.require_admin({"cognito:groups": ["Learners"]})
    assert exc.value.status_code == 403


def test_auth_disabled_returns_local_admin_principal(monkeypatch):
    monkeypatch.setattr(auth, "get_settings", lambda: SimpleNamespace(
        auth_required=False, cognito_issuer=None, cognito_audience=None))
    principal = auth.current_principal(None)
    assert auth.is_admin(principal)
