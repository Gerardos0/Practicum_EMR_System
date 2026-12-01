from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import settings

# Argon2id with OWASP's first recommended setting: 19 MiB of memory, 2 passes, 1 lane.
# The library default (64 MiB, 3 passes, 4 lanes) took about 1.3 s per sign-in on the
# hosted API's shared CPU. Older hashes still verify, and verify_and_update() moves
# them to this setting at the next sign-in.
password_hash = PasswordHash((Argon2Hasher(memory_cost=19456, time_cost=2, parallelism=1),))

# Used when a login email doesn't exist, so the response takes the same time
# either way (doesn't leak which emails are registered).
DUMMY_HASH = password_hash.hash("dummy-password-for-timing")


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def verify_and_update(password: str, hashed: str) -> tuple[bool, str | None]:
    """Check a password. When it matches a hash made with older settings, also return a new hash."""
    return password_hash.verify_and_update(password, hashed)


def create_access_token(
    subject: str,
    *,
    role: str | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload = {"sub": subject, "iat": now, "exp": expire, "type": "access"}
    if role:
        payload["role"] = role
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> str | None:
    payload = decode_access_payload(token)
    if payload is None:
        return None
    sub = payload.get("sub")
    return sub if isinstance(sub, str) else None


def decode_access_payload(token: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.InvalidTokenError:  # covers expired, bad signature, malformed
        return None
    if payload.get("type") != "access":
        return None
    return payload if isinstance(payload, dict) else None
