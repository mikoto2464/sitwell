"""Registration, login, token refresh/logout and QR link-code login."""

from __future__ import annotations

from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from sitwell_protocol import LINK_CODE_TTL_SECONDS, LinkCodeOut, LinkIn, LoginIn, RefreshIn, RegisterIn, TokenPair

from ..db import DbSession
from ..deps import Auth, Now, SettingsDep, client_ip
from ..errors import ApiError
from ..models import LinkCode, User
from ..ratelimit import RateLimiter
from ..security import (
    hash_password,
    new_link_code,
    normalize_link_code,
    password_needs_rehash,
    sha256_hex,
    verify_password,
)
from ..services.accounts import create_device, find_device_by_refresh, issue_tokens, revoke_device, rotate_refresh_token
from ..timeutil import is_valid_timezone

router = APIRouter(prefix="/auth", tags=["auth"])


def _limiter(request: Request) -> RateLimiter:
    return request.app.state.rate_limiter


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, request: Request, db: DbSession, settings: SettingsDep, now: Now) -> TokenPair:
    _limiter(request).hit(f"register:{client_ip(request)}", settings.register_attempts_per_ip)
    if not is_valid_timezone(body.timezone):
        raise ApiError(422, "invalid_timezone", f"unknown IANA timezone: {body.timezone!r}")
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        raise ApiError(409, "email_taken", "email already registered")
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        display_name=body.display_name,
        timezone=body.timezone,
        created_at=now,
    )
    db.add(user)
    db.flush()
    pair = issue_tokens(db, settings, create_device(db, user, body.device, now), now)
    db.commit()
    return pair


@router.post("/login")
def login(body: LoginIn, request: Request, db: DbSession, settings: SettingsDep, now: Now) -> TokenPair:
    email = body.email.lower()
    ip = client_ip(request)
    _limiter(request).hit(f"login-ip:{ip}", settings.login_attempts_per_ip)
    _limiter(request).hit(f"login:{ip}:{email}", settings.login_attempts_per_ip_email)
    user = db.scalar(select(User).where(User.email == email))
    password_ok = verify_password(user.password_hash if user else None, body.password)
    if user is None or not password_ok:
        raise ApiError(401, "invalid_credentials", "wrong email or password")
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    pair = issue_tokens(db, settings, create_device(db, user, body.device, now), now)
    db.commit()
    return pair


@router.post("/refresh")
def refresh(body: RefreshIn, db: DbSession, settings: SettingsDep, now: Now) -> TokenPair:
    pair = rotate_refresh_token(db, settings, body.refresh_token, now)
    db.commit()
    return pair


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: RefreshIn, db: DbSession, now: Now) -> Response:
    """Revoke the device owning ``refresh_token``. Idempotent; no access token required."""
    device = find_device_by_refresh(db, body.refresh_token)
    if device is not None:
        revoke_device(db, device, now)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/link-codes", status_code=status.HTTP_201_CREATED)
def create_link_code(request: Request, auth: Auth, db: DbSession, settings: SettingsDep, now: Now) -> LinkCodeOut:
    code = new_link_code()
    expires_at = now + timedelta(seconds=LINK_CODE_TTL_SECONDS)
    db.add(
        LinkCode(
            user_id=auth.user.id,
            created_by_device_id=auth.device.id,
            code_hash=sha256_hex(code),
            created_at=now,
            expires_at=expires_at,
            used_at=None,
        )
    )
    db.commit()
    base = settings.public_base_url or str(request.base_url).rstrip("/")
    return LinkCodeOut(
        code=code, expires_at=expires_at, link_uri=f"sitwell://link?server={quote(base, safe='')}&code={code}"
    )


@router.post("/link")
def link(body: LinkIn, request: Request, db: DbSession, settings: SettingsDep, now: Now) -> TokenPair:
    _limiter(request).hit(f"link:{client_ip(request)}", settings.link_attempts_per_ip)
    row = db.scalar(select(LinkCode).where(LinkCode.code_hash == sha256_hex(normalize_link_code(body.code))))
    if row is None or row.used_at is not None or row.expires_at <= now:
        raise ApiError(400, "invalid_link_code", "link code is invalid, expired or already used")
    row.used_at = now
    user = db.get(User, row.user_id)
    assert user is not None  # FK guarantees it
    pair = issue_tokens(db, settings, create_device(db, user, body.device, now), now)
    db.commit()
    return pair
