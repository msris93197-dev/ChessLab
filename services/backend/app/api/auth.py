"""Optional GitHub sign-in (P15.13). Guests keep working exactly as before; signing in is never required.

Flow (no cookies; the browser keeps using a bearer token):
1. POST /v1/auth/github/start, as the guest: the server stores the hash of a random `state`, tied to that guest,
   and returns GitHub's authorize URL.
2. GitHub sends the browser back to the frontend's /auth/callback?code=...&state=...
3. POST /v1/auth/github/complete {code, state}, as the same guest: the server checks the state (single use,
   10 minutes, same guest), asks GitHub who signed in, finds or creates the account, moves the guest's rows into
   it in the same transaction, deletes the guest (its token stops working) and returns a token for this device.
Because step 3 needs the guest's own token, nobody can claim another person's guest data.
"""

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.accounts import github
from app.accounts.claim import claim_guest_data
from app.config import get_settings
from app.db import get_db
from app.errors import ApiError
from app.models import Account, AccountSession, OAuthState, Visitor
from app.ratelimit import limit
from app.security import Identity, current_identity, expiry_from, hash_token, new_token

router = APIRouter(prefix="/v1/auth", tags=["accounts"])

STATE_TTL = timedelta(minutes=10)


class Providers(BaseModel):
    github: bool


class StartOut(BaseModel):
    authorize_url: str


class CompleteIn(BaseModel):
    code: str = Field(min_length=1, max_length=200)
    state: str = Field(min_length=20, max_length=200)


class Moved(BaseModel):
    games: int
    imports: int
    practice_sessions: int
    ratings: int


class SignedIn(BaseModel):
    token: str
    login: str
    moved: Moved


@router.get("/providers", response_model=Providers)
def providers() -> Providers:
    """Public and database-free: the frontend shows the sign-in button only when this says so."""
    return Providers(github=get_settings().github_enabled)


def _require_github() -> None:
    if not get_settings().github_enabled:
        raise ApiError(404, "SIGN_IN_DISABLED", "Sign-in is not enabled on this server.")


def _require_guest(identity: Identity) -> Visitor:
    if identity.account is not None:
        raise ApiError(409, "ALREADY_SIGNED_IN", "You are already signed in.")
    return identity.visitor


@router.post("/github/start", response_model=StartOut, dependencies=[Depends(limit("auth", max_calls=10, per_seconds=60))])
def start_github(identity: Identity = Depends(current_identity), db: Session = Depends(get_db)) -> StartOut:
    _require_github()
    guest = _require_guest(identity)
    state = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.execute(delete(OAuthState).where(OAuthState.expires_at < now))  # tidy old attempts as we go
    db.add(OAuthState(state_hash=hash_token(state), visitor_id=guest.id, expires_at=now + STATE_TTL))
    db.commit()
    return StartOut(authorize_url=github.authorize_url(state))


@router.post("/github/complete", response_model=SignedIn, dependencies=[Depends(limit("auth", max_calls=10, per_seconds=60))])
def complete_github(body: CompleteIn, identity: Identity = Depends(current_identity), db: Session = Depends(get_db)) -> SignedIn:
    _require_github()
    guest = _require_guest(identity)
    now = datetime.now(timezone.utc)
    # Single use: the state row is deleted whether or not it matches.
    stored = db.execute(delete(OAuthState).where(OAuthState.state_hash == hash_token(body.state)).returning(OAuthState)).scalar()
    db.commit()
    if stored is None or stored.expires_at < now or stored.visitor_id != guest.id:
        # The same answer for "unknown", "expired" and "started by someone else", so nothing is revealed.
        raise ApiError(
            400, "SIGN_IN_EXPIRED", "This sign-in link has expired or was started in another browser. Please try again."
        )
    try:
        user = github.fetch_user(body.code)
    except github.GitHubError as exc:
        raise ApiError(502, "GITHUB_ERROR", str(exc)) from exc

    account = db.scalar(
        select(Account).where(Account.provider == "github", Account.provider_user_id == user.id).with_for_update()
    )
    if account is None:
        # The account's data owner: a visitor row whose own token is never given to anyone.
        owner = Visitor(token_hash=hash_token(new_token()), expires_at=expiry_from(now))
        db.add(owner)
        db.flush()
        account = Account(owner_id=owner.id, provider="github", provider_user_id=user.id, login=user.login)
        db.add(account)
        db.flush()
    account.login = user.login
    moved = claim_guest_data(db, guest_id=guest.id, owner_id=account.owner_id)
    token = new_token()
    db.add(AccountSession(token_hash=hash_token(token), account_id=account.id, expires_at=expiry_from(now)))
    db.commit()
    return SignedIn(token=token, login=account.login, moved=Moved(**moved))


@router.post("/sign-out", status_code=204)
def sign_out(identity: Identity = Depends(current_identity), db: Session = Depends(get_db)) -> Response:
    """Ends this device's session only. The account and its data stay; other devices stay signed in."""
    if identity.session is not None:
        db.execute(delete(AccountSession).where(AccountSession.token_hash == identity.session.token_hash))
        db.commit()
    return Response(status_code=204)
