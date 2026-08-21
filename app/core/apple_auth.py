"""Apple Sign-In identity token verification.

An Apple identity token is a JWT signed with one of the RSA keys published at
https://appleid.apple.com/auth/keys. Verifying it means four things, all of
which are required — dropping any one of them turns the endpoint into an
authentication bypass:

1. The RS256 signature matches one of Apple's published keys.
2. ``iss`` is exactly ``https://appleid.apple.com``.
3. ``aud`` is one of *our* client IDs (the iOS bundle ID, or a Service ID for
   the web/Android flow). Without this check, a token Apple minted for a
   completely different app would be accepted here.
4. ``exp`` is present and in the future. Apple identity tokens live ~10 minutes.

Apple rotates its signing keys, so the key set is fetched on demand and cached.
An unknown ``kid`` forces exactly one refetch before giving up.
"""

import hashlib
import hmac
import logging
import time
from typing import Any, Dict, List, Optional

import httpx
from jose import jwt
from jose.exceptions import JWTError

logger = logging.getLogger(__name__)

APPLE_ISSUER = "https://appleid.apple.com"
APPLE_KEYS_URL = "https://appleid.apple.com/auth/keys"

# Apple's key set changes rarely. An hour keeps the request count negligible
# while still picking up a rotation without a restart.
_KEYS_TTL_SECONDS = 3600


class AppleTokenError(Exception):
    """Raised when an Apple identity token cannot be trusted."""


class _AppleKeyCache:
    """Caches Apple's JWKS, refetching on expiry or on an unknown ``kid``."""

    def __init__(self) -> None:
        self._keys: List[Dict[str, Any]] = []
        self._fetched_at: float = 0.0

    async def get_key(self, kid: str) -> Dict[str, Any]:
        stale = (time.monotonic() - self._fetched_at) > _KEYS_TTL_SECONDS
        if not self._keys or stale:
            await self._refresh()

        key = self._find(kid)
        if key is not None:
            return key

        # Cache holds a valid-but-older key set and Apple has since rotated.
        # One forced refetch, then we genuinely do not know this key.
        await self._refresh()
        key = self._find(kid)
        if key is None:
            raise AppleTokenError(f"Apple signing key '{kid}' is not in Apple's key set")
        return key

    def _find(self, kid: str) -> Optional[Dict[str, Any]]:
        for key in self._keys:
            if key.get("kid") == kid:
                return key
        return None

    async def _refresh(self) -> None:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.get(APPLE_KEYS_URL)
        except httpx.HTTPError as exc:
            raise AppleTokenError(f"Could not reach Apple's key endpoint: {exc}") from exc

        if response.status_code != 200:
            raise AppleTokenError(
                f"Apple's key endpoint returned HTTP {response.status_code}"
            )

        keys = response.json().get("keys") or []
        if not keys:
            raise AppleTokenError("Apple's key endpoint returned an empty key set")

        self._keys = keys
        self._fetched_at = time.monotonic()
        logger.info("Apple JWKS refreshed (%d keys)", len(keys))


_key_cache = _AppleKeyCache()


async def verify_apple_identity_token(
    identity_token: str,
    audiences: List[str],
) -> Dict[str, Any]:
    """Verify an Apple identity token and return its claims.

    Args:
        identity_token: The raw JWT from ``ASAuthorizationAppleIDCredential``.
        audiences: Client IDs we accept. For a native iOS app this is the
            bundle ID; a web/Android flow adds the Service ID.

    Raises:
        AppleTokenError: The token is malformed, unsigned, signed by an unknown
            key, issued by someone other than Apple, issued for a different
            app, or expired.
    """
    if not audiences:
        raise AppleTokenError(
            "No Apple client IDs configured — set APPLE_CLIENT_IDS in .env"
        )

    try:
        header = jwt.get_unverified_header(identity_token)
    except JWTError as exc:
        raise AppleTokenError(f"Malformed Apple token header: {exc}") from exc

    # Pin the algorithm before touching the payload. An attacker controls the
    # header, so accepting whatever it names would allow "alg": "none".
    algorithm = header.get("alg")
    if algorithm != "RS256":
        raise AppleTokenError(f"Unexpected Apple token algorithm: {algorithm!r}")

    kid = header.get("kid")
    if not kid:
        raise AppleTokenError("Apple token header carries no 'kid'")

    key = await _key_cache.get_key(kid)

    # python-jose validates a single audience per call, so try each configured
    # client ID and keep the last failure for the error message.
    last_error: Optional[JWTError] = None
    for audience in audiences:
        try:
            return jwt.decode(
                identity_token,
                key,
                algorithms=["RS256"],
                audience=audience,
                issuer=APPLE_ISSUER,
                options={
                    "require_exp": True,
                    "require_iss": True,
                    "require_aud": True,
                    # Only meaningful alongside an access_token, which we do
                    # not pass; stated explicitly so the intent is unambiguous.
                    "verify_at_hash": False,
                },
            )
        except JWTError as exc:
            last_error = exc

    raise AppleTokenError(f"Apple token rejected: {last_error}")


def verify_apple_nonce(token_nonce: Optional[str], raw_nonce: Optional[str]) -> None:
    """Check the token's ``nonce`` claim against the client's raw nonce.

    The client hands Apple ``sha256(raw_nonce)`` and hands us ``raw_nonce``;
    Apple copies what it was given into the ``nonce`` claim. Recomputing the
    hash here proves the token was minted for *this* sign-in attempt and is not
    a replay of one captured earlier.

    ``raw_nonce`` is optional on purpose: app versions already installed on
    users' phones do not send it, and they must keep working. Once a nonce
    *is* supplied, a mismatch is fatal.
    """
    if not raw_nonce:
        return

    expected = hashlib.sha256(raw_nonce.encode("utf-8")).hexdigest()
    if not token_nonce or not hmac.compare_digest(token_nonce, expected):
        raise AppleTokenError("Apple token nonce does not match the request")
