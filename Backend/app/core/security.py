import hashlib
import hmac
from collections import OrderedDict, deque
from datetime import UTC, datetime
from secrets import randbelow, token_hex
from threading import Lock
from time import monotonic

import jwt
from fastapi import HTTPException, Request
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.config import settings

passwords = PasswordHash((Argon2Hasher(),))
# Run the same expensive check for unknown emails and wrong passwords.
dummy_hash = passwords.hash(token_hex(32))
COOKIE = "warehouse_session"
ISSUER = "warehouse-intelligence"


def signing_key() -> str:
    key = settings.JWT_SECRET_KEY
    if len(key.strip()) < 32 or settings.JWT_ALGORITHM != "HS256":
        raise HTTPException(503, "Authentication is not configured.")
    return key


def create_token(user_id: int) -> tuple[str, str]:
    """Identify a revocable MySQL session. The signature alone never grants access."""
    now = datetime.now(UTC).replace(microsecond=0)
    session_id = token_hex(16)
    token = jwt.encode(
        {
            "iss": ISSUER,
            "sub": str(user_id),
            "jti": session_id,
            "iat": now,
        },
        signing_key(),
        algorithm="HS256",
    )
    return token, session_id


def read_token(token: str | None) -> tuple[int, str] | None:
    if not token:
        return None
    try:
        claims = jwt.decode(
            token,
            signing_key(),
            algorithms=["HS256"],
            issuer=ISSUER,
            # PyJWT still enforces exp on tokens issued before revision 0003.
            options={"require": ["sub", "iat", "jti", "iss"]},
        )
        return int(claims["sub"]), claims["jti"]
    except (jwt.InvalidTokenError, TypeError, ValueError):
        return None


def generate_otp(length: int = 6) -> str:
    """Cryptographically secure numeric OTP without predictable fallback patterns."""
    upper = 10**length
    return f"{randbelow(upper):0{length}d}"


def otp_hmac(user_id: int, otp: str) -> str:
    """Keyed HMAC-SHA256 digest of a one-time verification code."""
    key = signing_key().encode("utf-8")
    payload = f"otp:{user_id}:{otp}".encode()
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def verify_otp_hmac(user_id: int, otp: str, expected_digest: str) -> bool:
    return hmac.compare_digest(otp_hmac(user_id, otp), expected_digest)


def hash_reset_token(raw_token: str) -> str:
    """Keyed SHA-256 hash of a short-lived single-use password reset token."""
    key = signing_key().encode("utf-8")
    return hmac.new(key, f"reset:{raw_token}".encode(), hashlib.sha256).hexdigest()


class AttemptLimiter:
    """Single-process sliding window, keyed by client address and operation."""

    def __init__(self):
        self._attempts: dict[tuple[str, str], deque[float]] = {}
        self._recovery: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = Lock()

    def check_recovery(self, email: str, *, resend: bool) -> None:
        """Charge every valid destination before any account lookup or mail attempt."""
        key = hmac.new(
            signing_key().encode(), b"recovery-limit:" + email.lower().encode(), hashlib.sha256
        ).hexdigest()
        window = settings.OTP_RESEND_WINDOW_MINUTES * 60
        cooldown = settings.OTP_RESEND_COOLDOWN_SECONDS
        with self._lock:
            now = monotonic()
            # Successful admissions are in last-request order. Expire inactive
            # addresses and bound this per-process cache even for random input.
            while self._recovery and next(iter(self._recovery.values()))[-1] <= now - window:
                self._recovery.popitem(last=False)
            events = self._recovery.get(key)
            if events is None:
                if len(self._recovery) >= 10_000:
                    raise HTTPException(429, "Too many requests. Try again later.")
                events = self._recovery[key] = deque()
            while events and events[0] <= now - window:
                events.popleft()
            if len(events) >= settings.OTP_MAX_RESENDS_WINDOW + 1:
                raise HTTPException(
                    429, "Too many verification code requests. Please try again later.",
                    headers={"Retry-After": str(window)},
                )
            if resend and events and now - events[-1] < cooldown:
                raise HTTPException(
                    429, "Please wait before requesting another verification code.",
                    headers={"Retry-After": str(cooldown)},
                )
            events.append(now)
            self._recovery.move_to_end(key)

    def check(self, request: Request, limit: int):
        host = request.client.host if request.client else "unknown"
        key = (host, request.url.path)
        with self._lock:
            now = monotonic()
            for old_key, events in list(self._attempts.items()):
                if events[-1] <= now - 60:
                    del self._attempts[old_key]
            attempts = self._attempts.setdefault(key, deque())
            while attempts and attempts[0] <= now - 60:
                attempts.popleft()
            if len(attempts) >= limit:
                raise HTTPException(
                    429,
                    "Too many attempts. Try again in a minute.",
                    headers={"Retry-After": "60"},
                )
            attempts.append(now)


attempts = AttemptLimiter()
