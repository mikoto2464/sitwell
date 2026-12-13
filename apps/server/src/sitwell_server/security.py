"""Password hashing, access JWTs and opaque refresh/link secrets."""

from __future__ import annotations

import hashlib
import secrets
import time
import uuid
from dataclasses import dataclass

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from .errors import ApiError

JWT_ALGORITHM = "HS256"
_hasher = PasswordHasher()
# Verified against when the email is unknown so login timing does not reveal accounts.
_DUMMY_HASH = _hasher.hash("sitwell-dummy-password")
# Link codes: no 0/O/1/I to survive manual typing.
_LINK_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
LINK_CODE_LENGTH = 8


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def new_link_code() -> str:
    return "".join(secrets.choice(_LINK_ALPHABET) for _ in range(LINK_CODE_LENGTH))


def normalize_link_code(code: str) -> str:
    return code.strip().replace("-", "").replace(" ", "").upper()


@dataclass(frozen=True)
class AccessClaims:
    user_id: uuid.UUID
    device_id: uuid.UUID


def create_access_token(secret: str, user_id: uuid.UUID, device_id: uuid.UUID, lifetime_seconds: int) -> str:
    # Wall-clock time on purpose: JWT validation in PyJWT uses it too.
    now = int(time.time())
    payload = {"sub": str(user_id), "did": str(device_id), "iat": now, "exp": now + lifetime_seconds, "typ": "access"}
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def decode_access_token(secret: str, token: str) -> AccessClaims:
    try:
        payload = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM], options={"require": ["exp", "sub", "did"]})
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(401, "token_expired", "access token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise ApiError(401, "invalid_token", "invalid access token") from exc
    if payload.get("typ") != "access":
        raise ApiError(401, "invalid_token", "invalid access token")
    try:
        return AccessClaims(uuid.UUID(payload["sub"]), uuid.UUID(payload["did"]))
    except (ValueError, TypeError) as exc:
        raise ApiError(401, "invalid_token", "invalid access token") from exc
