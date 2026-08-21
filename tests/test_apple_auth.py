"""Tests for Apple identity token verification (app/core/apple_auth.py).

These do not touch the network or the database. A throwaway RSA key stands in
for Apple's signing key, so a token can be forged in every way an attacker
would try and each attempt asserted to fail.
"""

import base64
import hashlib
import json
import time
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

from app.core import apple_auth
from app.core.apple_auth import (
    APPLE_ISSUER,
    AppleTokenError,
    verify_apple_identity_token,
    verify_apple_nonce,
)

BUNDLE_ID = "com.Gloubex"
KID = "test-kid-1"


def _b64u_uint(value: int) -> str:
    raw = value.to_bytes((value.bit_length() + 7) // 8, "big")
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _make_keypair(kid: str = KID):
    """Return (signing PEM, public JWK) for a fresh RSA key."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()
    numbers = private_key.public_key().public_numbers()
    jwk = {
        "kty": "RSA",
        "kid": kid,
        "use": "sig",
        "alg": "RS256",
        "n": _b64u_uint(numbers.n),
        "e": _b64u_uint(numbers.e),
    }
    return pem, jwk


# One keypair for the whole module: this is "Apple's" key.
APPLE_PEM, APPLE_JWK = _make_keypair()


@pytest.fixture(autouse=True)
def stub_apple_jwks(monkeypatch):
    """Serve APPLE_JWK instead of fetching https://appleid.apple.com/auth/keys.

    Patching _refresh rather than the cache contents means the unknown-kid path
    still exercises its real refetch-then-give-up logic, without a network call.
    """

    async def fake_refresh(self):
        self._keys = [APPLE_JWK]
        self._fetched_at = time.monotonic()

    monkeypatch.setattr(apple_auth._AppleKeyCache, "_refresh", fake_refresh)
    # Force the stub to be consulted even if an earlier test warmed the cache.
    apple_auth._key_cache._keys = []
    apple_auth._key_cache._fetched_at = 0.0
    yield
    apple_auth._key_cache._keys = []
    apple_auth._key_cache._fetched_at = 0.0


def _claims(**overrides):
    now = datetime.now(timezone.utc)
    claims = {
        "iss": APPLE_ISSUER,
        "aud": BUNDLE_ID,
        "sub": "001234.abcdef0123456789.1234",
        "email": "someone@privaterelay.appleid.com",
        "email_verified": "true",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=10)).timestamp()),
    }
    claims.update(overrides)
    return claims


def _sign(claims, pem=APPLE_PEM, kid=KID):
    return jwt.encode(claims, pem, algorithm="RS256", headers={"kid": kid})


# --- the happy path ---------------------------------------------------------


@pytest.mark.asyncio
async def test_valid_token_is_accepted():
    token = _sign(_claims())
    result = await verify_apple_identity_token(token, [BUNDLE_ID])
    assert result["sub"] == "001234.abcdef0123456789.1234"
    assert result["email"] == "someone@privaterelay.appleid.com"


@pytest.mark.asyncio
async def test_second_configured_audience_is_tried():
    """A Service ID for the web flow must not break the bundle-ID flow."""
    token = _sign(_claims())
    result = await verify_apple_identity_token(
        token, ["com.gloubex.service", BUNDLE_ID]
    )
    assert result["sub"].startswith("001234.")


@pytest.mark.asyncio
async def test_token_without_email_is_accepted():
    """Apple omits `email` on repeat sign-ins when the user hid it."""
    claims = _claims()
    del claims["email"]
    result = await verify_apple_identity_token(_sign(claims), [BUNDLE_ID])
    assert result.get("email") is None
    assert result["sub"]


# --- forgeries and misuse --------------------------------------------------


@pytest.mark.asyncio
async def test_token_for_another_app_is_rejected():
    """The check that was missing: aud must be our own client ID."""
    token = _sign(_claims(aud="com.someone.else"))
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(token, [BUNDLE_ID])


@pytest.mark.asyncio
async def test_token_from_another_issuer_is_rejected():
    token = _sign(_claims(iss="https://evil.example.com"))
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(token, [BUNDLE_ID])


@pytest.mark.asyncio
async def test_expired_token_is_rejected():
    past = datetime.now(timezone.utc) - timedelta(minutes=30)
    token = _sign(_claims(exp=int(past.timestamp())))
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(token, [BUNDLE_ID])


@pytest.mark.asyncio
async def test_token_without_exp_is_rejected():
    claims = _claims()
    del claims["exp"]
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(_sign(claims), [BUNDLE_ID])


@pytest.mark.asyncio
async def test_unsigned_alg_none_token_is_rejected():
    """The exact forgery the old get_unverified_claims() code accepted."""

    def b64u(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).decode().rstrip("=")

    header = b64u(json.dumps({"alg": "none", "kid": KID}).encode())
    payload = b64u(json.dumps(_claims(sub="victim-apple-id")).encode())
    token = f"{header}.{payload}."

    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(token, [BUNDLE_ID])


@pytest.mark.asyncio
async def test_token_signed_by_a_different_key_is_rejected():
    """An attacker's own RSA key, reusing Apple's kid."""
    attacker_pem, _ = _make_keypair(kid=KID)
    token = _sign(_claims(sub="victim-apple-id"), pem=attacker_pem, kid=KID)
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(token, [BUNDLE_ID])


@pytest.mark.asyncio
async def test_tampered_payload_is_rejected():
    token = _sign(_claims())
    header, payload, signature = token.split(".")
    forged_payload = (
        base64.urlsafe_b64encode(json.dumps(_claims(sub="victim")).encode())
        .decode()
        .rstrip("=")
    )
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(
            f"{header}.{forged_payload}.{signature}", [BUNDLE_ID]
        )


@pytest.mark.asyncio
async def test_unknown_kid_is_rejected():
    other_pem, _ = _make_keypair(kid="rotated-away")
    token = _sign(_claims(), pem=other_pem, kid="rotated-away")
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(token, [BUNDLE_ID])


@pytest.mark.asyncio
async def test_garbage_token_is_rejected():
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token("not-a-jwt", [BUNDLE_ID])


@pytest.mark.asyncio
async def test_empty_audience_config_rejects_everything():
    """A missing APPLE_CLIENT_IDS must fail closed, not open."""
    token = _sign(_claims())
    with pytest.raises(AppleTokenError):
        await verify_apple_identity_token(token, [])


# --- nonce -----------------------------------------------------------------


def test_matching_nonce_passes():
    raw = "abc123-random"
    hashed = hashlib.sha256(raw.encode()).hexdigest()
    verify_apple_nonce(hashed, raw)  # does not raise


def test_mismatched_nonce_is_rejected():
    hashed = hashlib.sha256(b"a-different-nonce").hexdigest()
    with pytest.raises(AppleTokenError):
        verify_apple_nonce(hashed, "abc123-random")


def test_missing_nonce_claim_is_rejected_when_client_sent_one():
    with pytest.raises(AppleTokenError):
        verify_apple_nonce(None, "abc123-random")


def test_nonce_check_is_skipped_for_older_clients():
    """App versions already installed do not send raw_nonce; they must work."""
    verify_apple_nonce(None, None)
    verify_apple_nonce("whatever-apple-put-here", None)
