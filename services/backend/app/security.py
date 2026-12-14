"""Credentials: a random opaque token the browser keeps; the database stores only its hash.

A token is either a guest token (visitors.token_hash) or, from P15.13, a signed-in device's token
(account_sessions.token_hash) that acts as the account's owner visitor. Every route keeps using the
visitor id as the owner, so signed-in and guest data follow exactly the same ownership checks."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.models import Account, AccountSession, Visitor

bearer = HTTPBearer(auto_error=False)


def new_token() -> str:
    # 32 random bytes = 256 bits of entropy; unguessable, so a fast hash is enough (no bcrypt needed).
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def expiry_from(now: datetime) -> datetime:
    return now + timedelta(days=get_settings().session_ttl_days)


@dataclass
class Identity:
    visitor: Visitor  # the data owner
    account: Account | None = None  # set when the token is a signed-in device's token
    session: AccountSession | None = None


def current_identity(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Identity:
    """FastAPI dependency. Any route that declares it (or current_visitor) is private to the token's owner."""
    if creds is None:
        raise ApiError(401, "AUTH_REQUIRED", "Missing guest token.")
    token_hash = hash_token(creds.credentials)
    now = datetime.now(timezone.utc)
    identity: Identity | None = None
    visitor = db.scalar(select(Visitor).where(Visitor.token_hash == token_hash))
    if visitor is not None and visitor.expires_at >= now:
        identity = Identity(visitor)
    elif visitor is None:
        session = db.get(AccountSession, token_hash)
        if session is not None and session.expires_at >= now:
            account = db.get(Account, session.account_id)
            owner = db.get(Visitor, account.owner_id) if account else None
            if account and owner:
                session.expires_at = expiry_from(now)
                identity = Identity(owner, account, session)
    if identity is None:
        raise ApiError(401, "AUTH_INVALID", "Your session has expired or is invalid.")
    # Sliding expiry: active visitors keep their data; inactive guests are cleaned up later.
    identity.visitor.last_seen_at = now
    identity.visitor.expires_at = expiry_from(now)
    db.commit()
    return identity


def current_visitor(identity: Identity = Depends(current_identity)) -> Visitor:
    return identity.visitor
