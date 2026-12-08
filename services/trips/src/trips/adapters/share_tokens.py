"""Signed share tokens: base64url(payload).base64url(HMAC-SHA256)."""

import base64
import hashlib
import hmac
import json
from datetime import UTC, datetime
from uuid import UUID

from trips.application.ports import ShareClaims


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class HMACShareTokens:
    def __init__(self, secret: str) -> None:
        self._key = secret.encode()

    def issue(self, claims: ShareClaims) -> str:
        payload = {
            "t": str(claims.trip_id),
            "r": str(claims.request_id),
            "e": int(claims.expires_at.timestamp()),
        }
        body = _b64(json.dumps(payload, separators=(",", ":")).encode())
        return f"{body}.{self._sign(body)}"

    def read(self, token: str) -> ShareClaims | None:
        body, dot, signature = token.partition(".")
        if not dot or not hmac.compare_digest(signature.encode(), self._sign(body).encode()):
            return None
        try:
            data = json.loads(_unb64(body))
            return ShareClaims(
                trip_id=UUID(data["t"]),
                request_id=UUID(data["r"]),
                expires_at=datetime.fromtimestamp(data["e"], UTC),
            )
        except (ValueError, KeyError, TypeError):
            return None

    def _sign(self, body: str) -> str:
        return _b64(hmac.new(self._key, body.encode(), hashlib.sha256).digest())
