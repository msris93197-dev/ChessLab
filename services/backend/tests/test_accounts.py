"""P15.13: optional GitHub sign-in that claims guest data. GitHub is never called: `fetch_user` is replaced by a fake,
and the real HTTP code is tested against httpx.MockTransport."""

from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import select, update

from app import cleanup
from app.accounts import github
from app.config import get_settings
from app.db import SessionLocal
from app.models import Account, AccountSession, ConceptRating, OAuthState, Visitor
from app.security import hash_token

GAME = '[White "me"]\n[Black "Stockfish"]\n[Result "1-0"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n'
OTHER_GAME = '[White "me"]\n[Black "Stockfish"]\n[Result "0-1"]\n\n1. f3 e5 2. g4 Qh4# 0-1\n'


@pytest.fixture
def github_on(monkeypatch):
    """Turns sign-in on and makes GitHub answer with whoever `users[code]` says."""
    settings = get_settings()
    monkeypatch.setattr(settings, "github_client_id", "test-client-id")
    monkeypatch.setattr(settings, "github_client_secret", type(settings.github_client_secret)("test-secret"))
    users = {"alice-code": github.GitHubUser(id="1001", login="alice"), "bob-code": github.GitHubUser(id="2002", login="bob")}

    def fake_fetch_user(code: str) -> github.GitHubUser:
        if code not in users:
            raise github.GitHubError("GitHub did not accept the sign-in code.")
        return users[code]

    monkeypatch.setattr(github, "fetch_user", fake_fetch_user)
    return users


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def guest(client) -> str:
    return client.post("/v1/sessions").json()["token"]


def start(client, token: str) -> str:
    response = client.post("/v1/auth/github/start", headers=bearer(token))
    assert response.status_code == 200, response.text
    return parse_qs(urlparse(response.json()["authorize_url"]).query)["state"][0]


def sign_in(client, token: str, code: str = "alice-code"):
    state = start(client, token)
    return client.post("/v1/auth/github/complete", json={"code": code, "state": state}, headers=bearer(token))


def save(client, token: str, pgn: str = GAME) -> str:
    response = client.post("/v1/games", json={"pgn": pgn, "player_color": "white"}, headers=bearer(token))
    assert response.status_code == 201
    return response.json()["game_id"]


def set_rating(owner_token: str, concept: str, rating: float, attempts: int) -> None:
    with SessionLocal() as db:
        owner = db.scalar(select(Visitor.id).where(Visitor.token_hash == hash_token(owner_token)))
        if owner is None:  # a signed-in device: the data owner is the account's owner visitor
            session = db.get(AccountSession, hash_token(owner_token))
            owner = db.get(Account, session.account_id).owner_id
        db.add(ConceptRating(owner_id=owner, concept=concept, rating=rating, attempts=attempts, model_version="elo-v1"))
        db.commit()


def games_of(client, token: str) -> list[str]:
    response = client.get("/v1/games", headers=bearer(token))
    assert response.status_code == 200
    return sorted(g["id"] for g in response.json())


# Off by default


def test_sign_in_is_hidden_and_refused_when_not_configured(client):
    assert client.get("/v1/auth/providers").json() == {"github": False}
    response = client.post("/v1/auth/github/start", headers=bearer(guest(client)))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SIGN_IN_DISABLED"


def test_providers_reports_github_when_configured(client, github_on):
    assert client.get("/v1/auth/providers").json() == {"github": True}


def test_start_returns_github_url_with_a_single_use_state(client, github_on):
    token = guest(client)
    response = client.post("/v1/auth/github/start", headers=bearer(token))
    url = urlparse(response.json()["authorize_url"])
    query = parse_qs(url.query)
    assert (url.scheme, url.netloc, url.path) == ("https", "github.com", "/login/oauth/authorize")
    assert query["client_id"] == ["test-client-id"]
    assert query["redirect_uri"] == [get_settings().auth_redirect_url]
    assert "scope" not in query  # public profile only
    assert "client_secret" not in response.text and "test-secret" not in response.text
    with SessionLocal() as db:  # only the hash of the state is stored
        assert db.get(OAuthState, hash_token(query["state"][0])) is not None


# The main flow


def test_signing_in_moves_guest_data_and_retires_the_guest_token(client, github_on, fork_puzzle):
    token = guest(client)
    game_id = save(client, token)
    sid = client.post("/v1/practice/sessions", json={"concept": "knight_fork"}, headers=bearer(token)).json()["session_id"]
    for uci in ("d5c7", "c7a8"):  # solve the puzzle, so the guest has a practice rating
        client.post(f"/v1/practice/sessions/{sid}/moves", json={"uci": uci}, headers=bearer(token))
    before = client.get("/v1/progress", headers=bearer(token)).json()["concepts"]

    response = sign_in(client, token)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["login"] == "alice"
    assert body["moved"] == {"games": 1, "imports": 0, "practice_sessions": 1, "ratings": 1}

    account_token = body["token"]
    assert client.get("/v1/me", headers=bearer(token)).status_code == 401  # the guest token no longer works
    me = client.get("/v1/me", headers=bearer(account_token)).json()
    assert me["account"] == {"provider": "github", "login": "alice"}
    assert games_of(client, account_token) == [game_id]
    assert client.get(f"/v1/games/{game_id}/review", headers=bearer(account_token)).status_code == 200
    after = client.get("/v1/progress", headers=bearer(account_token)).json()["concepts"]
    assert after == before and after[0]["rating_attempts"] == 1  # findings counts and ratings came along


def test_a_second_device_sees_the_same_games_findings_and_ratings(client, github_on):
    laptop = guest(client)
    laptop_game = save(client, laptop)
    set_rating(laptop, "knight_fork", 1550, attempts=6)
    laptop_account = sign_in(client, laptop).json()["token"]

    phone = guest(client)
    phone_game = save(client, phone, OTHER_GAME)
    set_rating(phone, "knight_fork", 1400, attempts=2)  # fewer attempts: the account keeps 1550
    set_rating(phone, "hanging_piece", 1480, attempts=3)  # new concept: moves over
    phone_account = sign_in(client, phone).json()["token"]

    expected = sorted([laptop_game, phone_game])
    assert games_of(client, laptop_account) == expected  # the first device is still signed in
    assert games_of(client, phone_account) == expected
    with SessionLocal() as db:
        owner = db.scalar(select(Account.owner_id).where(Account.provider_user_id == "1001"))
        ratings = {
            r.concept: (r.rating, r.attempts) for r in db.scalars(select(ConceptRating).where(ConceptRating.owner_id == owner))
        }
        assert ratings == {"knight_fork": (1550, 6), "hanging_piece": (1480, 3)}
        assert db.scalar(select(Account).where(Account.provider_user_id == "1001")) is not None
        assert len(db.scalars(select(Account)).all()) == 1


def test_a_rating_with_more_attempts_replaces_the_accounts(client, github_on):
    first = guest(client)
    set_rating(first, "knight_fork", 1500, attempts=1)
    account = sign_in(client, first).json()["token"]
    second = guest(client)
    set_rating(second, "knight_fork", 1700, attempts=9)
    sign_in(client, second)
    with SessionLocal() as db:
        owner = db.get(Account, db.get(AccountSession, hash_token(account)).account_id).owner_id
        rating = db.scalar(select(ConceptRating).where(ConceptRating.owner_id == owner))
        assert (rating.rating, rating.attempts) == (1700, 9)


def test_the_same_game_on_two_devices_is_kept_once(client, github_on):
    laptop = guest(client)
    kept = save(client, laptop)
    account = sign_in(client, laptop).json()["token"]
    phone = guest(client)
    save(client, phone)  # the same moves: same fingerprint
    response = sign_in(client, phone)
    assert response.json()["moved"]["games"] == 0
    assert games_of(client, account) == [kept]


# Ownership: nobody can claim someone else's guest data


def test_a_state_started_by_one_guest_cannot_be_used_by_another(client, github_on):
    victim = guest(client)
    victim_game = save(client, victim)
    attacker = guest(client)
    state = start(client, victim)  # e.g. a leaked callback URL
    response = client.post("/v1/auth/github/complete", json={"code": "bob-code", "state": state}, headers=bearer(attacker))
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "SIGN_IN_EXPIRED"
    assert games_of(client, victim) == [victim_game]  # untouched, and still the victim's
    assert games_of(client, attacker) == []
    retry = client.post("/v1/auth/github/complete", json={"code": "alice-code", "state": state}, headers=bearer(victim))
    assert retry.status_code == 400  # single use: the failed attempt burned the state


def test_a_state_cannot_be_reused(client, github_on):
    token = guest(client)
    state = start(client, token)
    assert (
        client.post("/v1/auth/github/complete", json={"code": "alice-code", "state": state}, headers=bearer(token)).status_code
        == 200
    )
    other = guest(client)
    again = client.post("/v1/auth/github/complete", json={"code": "alice-code", "state": state}, headers=bearer(other))
    assert again.status_code == 400


def test_an_expired_state_is_refused(client, github_on):
    token = guest(client)
    state = start(client, token)
    with SessionLocal() as db:
        db.execute(update(OAuthState).values(expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        db.commit()
    response = client.post("/v1/auth/github/complete", json={"code": "alice-code", "state": state}, headers=bearer(token))
    assert response.status_code == 400


def test_another_account_never_sees_alices_data(client, github_on):
    alice = guest(client)
    alice_game = save(client, alice)
    alice_account = sign_in(client, alice, "alice-code").json()["token"]
    bob_account = sign_in(client, guest(client), "bob-code").json()["token"]
    assert games_of(client, bob_account) == []
    assert client.get(f"/v1/games/{alice_game}", headers=bearer(bob_account)).status_code == 404
    assert games_of(client, alice_account) == [alice_game]


def test_a_signed_in_device_cannot_start_another_sign_in(client, github_on):
    account = sign_in(client, guest(client)).json()["token"]
    response = client.post("/v1/auth/github/start", headers=bearer(account))
    assert response.status_code == 409


def test_a_bad_github_code_changes_nothing(client, github_on):
    token = guest(client)
    game = save(client, token)
    response = sign_in(client, token, code="forged")
    assert response.status_code == 502
    assert games_of(client, token) == [game]  # still a working guest with its data


# Signing out, deleting, cleanup


def test_sign_out_ends_only_this_device(client, github_on):
    laptop = sign_in(client, guest(client)).json()["token"]
    phone = sign_in(client, guest(client)).json()["token"]
    assert client.post("/v1/auth/sign-out", headers=bearer(phone)).status_code == 204
    assert client.get("/v1/me", headers=bearer(phone)).status_code == 401
    assert client.get("/v1/me", headers=bearer(laptop)).status_code == 200


def test_delete_my_data_deletes_the_account_on_every_device(client, github_on):
    laptop_guest = guest(client)
    save(client, laptop_guest)
    laptop = sign_in(client, laptop_guest).json()["token"]
    phone = sign_in(client, guest(client)).json()["token"]
    assert client.delete("/v1/me/data", headers=bearer(phone)).status_code == 204
    assert client.get("/v1/me", headers=bearer(laptop)).status_code == 401
    with SessionLocal() as db:
        assert db.scalars(select(Account)).all() == []
        assert db.scalars(select(AccountSession)).all() == []


def test_cleanup_keeps_accounts_but_expires_idle_guests_and_device_sessions(client, github_on):
    account = sign_in(client, guest(client)).json()["token"]
    idle_guest = guest(client)
    past = datetime.now(timezone.utc) - timedelta(days=1)
    with SessionLocal() as db:
        db.execute(update(Visitor).values(expires_at=past))
        db.commit()
    summary = cleanup.run()
    assert summary["expired_visitors_deleted"] == 1  # the idle guest, not the account's owner
    assert client.get("/v1/me", headers=bearer(idle_guest)).status_code == 401
    assert client.get("/v1/me", headers=bearer(account)).status_code == 200
    with SessionLocal() as db:
        db.execute(update(AccountSession).values(expires_at=past))
        db.commit()
    assert cleanup.run()["expired_account_sessions_deleted"] == 1
    assert client.get("/v1/me", headers=bearer(account)).status_code == 401


# The GitHub HTTP calls themselves


def _github(monkeypatch, handler):
    settings = get_settings()
    monkeypatch.setattr(settings, "github_client_id", "cid")
    monkeypatch.setattr(settings, "github_client_secret", type(settings.github_client_secret)("csecret"))
    real_client = httpx.Client
    monkeypatch.setattr(github.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))


def test_fetch_user_exchanges_the_code_and_reads_the_profile(monkeypatch):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path == "/login/oauth/access_token":
            form = parse_qs(request.content.decode())
            assert form["client_secret"] == ["csecret"] and form["code"] == ["abc"]
            return httpx.Response(200, json={"access_token": "gho_x", "token_type": "bearer", "scope": ""})
        assert request.headers["Authorization"] == "Bearer gho_x"
        return httpx.Response(200, json={"id": 1001, "login": "alice"})

    _github(monkeypatch, handler)
    assert github.fetch_user("abc") == github.GitHubUser(id="1001", login="alice")
    assert [r.url.host for r in seen] == ["github.com", "api.github.com"]


def test_fetch_user_rejects_a_bad_code(monkeypatch):
    _github(monkeypatch, lambda request: httpx.Response(200, json={"error": "bad_verification_code"}))
    with pytest.raises(github.GitHubError):
        github.fetch_user("expired")


def test_fetch_user_survives_github_being_down(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    _github(monkeypatch, handler)
    with pytest.raises(github.GitHubError):
        github.fetch_user("abc")
