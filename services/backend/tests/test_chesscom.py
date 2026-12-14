"""Chess.com importer tests that run OFFLINE: saved API responses are served by httpx.MockTransport, so CI never
calls Chess.com. Fixtures: the archive list and three real games from one month of a public account (two standard
games and one Chess960 game), saved on 2026-12-14."""

import json
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.db import SessionLocal
from app.domain.pgn import parse_single
from app.importers import chesscom
from app.jobs import queue
from app.jobs.handlers import handle_import_chesscom
from app.jobs.queue import PermanentError, RetryableError
from app.models import Game, ImportRun

FIXTURES = Path(__file__).parent / "fixtures"
ARCHIVES = json.loads((FIXTURES / "chesscom_archives.json").read_text(encoding="utf-8"))
MONTH = json.loads((FIXTURES / "chesscom_month.json").read_text(encoding="utf-8"))
NOV, DEC = ARCHIVES["archives"]  # oldest first, as the API returns them
ARCHIVES_URL = "https://api.chess.com/pub/player/hikaru/games/archives"
UA = "ChessLab tests"


def standard_game(newest: bool = True) -> dict:
    games = [g for g in MONTH["games"] if g["rules"] == "chess"]
    return games[-1] if newest else games[0]


@pytest.fixture
def serve(monkeypatch):
    """serve({url: response}) makes every httpx.Client in chesscom talk to a fake server; returns the URLs requested."""
    real_client = httpx.Client

    def install(routes: dict, user_agent: str = UA) -> list[str]:
        requested: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            requested.append(url)
            assert request.headers["User-Agent"] == user_agent
            route = routes.get(url)
            if route is None:
                return httpx.Response(404)
            if isinstance(route, Exception):
                raise route
            return route if isinstance(route, httpx.Response) else httpx.Response(200, json=route)

        monkeypatch.setattr(chesscom.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
        monkeypatch.setattr(chesscom.time, "sleep", lambda s: None)  # the polite pause, without waiting in tests
        return requested

    return install


# normalize()


def test_normalize_real_game():
    game = chesscom.normalize(standard_game(), "hikaru")
    assert game is not None
    assert game.source_game_id == "23deaeab-ed0d-11f1-9aae-3c219501000f"
    assert game.player_color == "black"
    assert game.time_control == "blitz"
    assert game.played_at == datetime(2026, 11, 30, 22, 32, 19, tzinfo=timezone.utc)


def test_player_colour_ignores_case_and_unknown_names():
    raw = standard_game()
    assert chesscom.normalize(raw, "HIKARU").player_color == "black"
    assert chesscom.normalize(raw, "theloyalwolf").player_color == "white"
    assert chesscom.normalize(raw, "someone_else").player_color is None


def test_variants_and_games_without_pgn_are_skipped():
    variant = next(g for g in MONTH["games"] if g["rules"] == "chess960")  # a real Chess960 game
    assert chesscom.normalize(variant, "hikaru") is None
    assert chesscom.normalize({**standard_game(), "pgn": ""}, "hikaru") is None


def test_game_id_falls_back_to_the_url():
    raw = {k: v for k, v in standard_game().items() if k != "uuid"}
    assert chesscom.normalize(raw, "hikaru").source_game_id == raw["url"].rsplit("/", 1)[-1]


def test_fixture_pgn_passes_our_validation():
    # Chess.com PGNs carry clock comments ({[%clk 0:03:00]}) and extra headers; our parser must accept them.
    parsed = parse_single(chesscom.normalize(standard_game(), "hikaru").pgn)
    assert parsed.ply_count == 112
    assert parsed.result == "0-1"


# fetch_raw(): the month walk


def test_walks_newest_month_and_newest_game_first(serve):
    requested = serve({ARCHIVES_URL: ARCHIVES, DEC: {"games": []}, NOV: MONTH})
    games = list(chesscom.fetch_raw("Hikaru", 10, UA))  # the username is lower-cased for the URL
    assert [g["uuid"] for g in games] == [g["uuid"] for g in reversed(MONTH["games"])]
    assert requested == [ARCHIVES_URL, DEC, NOV]  # the empty month is skipped, not an error


def test_stops_at_max_games_without_fetching_older_months(serve):
    requested = serve({ARCHIVES_URL: ARCHIVES, DEC: MONTH, NOV: MONTH})
    games = list(chesscom.fetch_raw("hikaru", 2, UA))
    assert [g["uuid"] for g in games] == [g["uuid"] for g in reversed(MONTH["games"])][:2]
    assert requested == [ARCHIVES_URL, DEC]  # November was never requested


def test_never_follows_an_unexpected_url(serve):
    evil = "https://evil.example/pub/player/hikaru/games/2026/12"
    requested = serve({ARCHIVES_URL: {"archives": [NOV, evil]}, NOV: MONTH})
    assert len(list(chesscom.fetch_raw("hikaru", 10, UA))) == 3
    assert evil not in requested


def test_player_with_no_archives_gives_no_games(serve):
    serve({ARCHIVES_URL: {"archives": []}})
    assert list(chesscom.fetch_raw("hikaru", 10, UA)) == []


# fetch_raw(): errors become job-queue errors


@pytest.mark.parametrize("status", [404, 410])
def test_unknown_or_closed_account_is_permanent(serve, status):
    serve({ARCHIVES_URL: httpx.Response(status)})
    with pytest.raises(PermanentError) as exc:
        list(chesscom.fetch_raw("hikaru", 10, UA))
    assert exc.value.code == "USER_NOT_FOUND"


def test_forbidden_is_permanent(serve):
    serve({ARCHIVES_URL: httpx.Response(403)})
    with pytest.raises(PermanentError) as exc:
        list(chesscom.fetch_raw("hikaru", 10, UA))
    assert exc.value.code == "PROVIDER_FORBIDDEN"


@pytest.mark.parametrize(
    ("response", "code", "retry_after"),
    [
        (httpx.Response(429), "PROVIDER_RATE_LIMITED", 120),
        (httpx.Response(503), "PROVIDER_UNAVAILABLE", None),
        (httpx.ReadTimeout("slow"), "PROVIDER_TIMEOUT", None),
        (httpx.ConnectError("down"), "PROVIDER_NETWORK", None),
    ],
)
def test_temporary_failures_are_retryable(serve, response, code, retry_after):
    serve({ARCHIVES_URL: ARCHIVES, DEC: response})  # fails on the month, after the archive list worked
    with pytest.raises(RetryableError) as exc:
        list(chesscom.fetch_raw("hikaru", 10, UA))
    assert exc.value.code == code
    assert exc.value.retry_after_s == retry_after


# The import job, end to end (P15.08 handler + this module), still offline


def test_import_job_stores_standard_games_once(client, auth, serve):
    serve({ARCHIVES_URL: ARCHIVES, DEC: {"games": []}, NOV: MONTH}, user_agent=get_settings().provider_user_agent)
    headers = auth()
    body = {"provider": "chesscom", "username": "hikaru", "max_games": 10}

    def run_import() -> dict:
        assert client.post("/v1/imports", json=body, headers=headers).status_code == 202
        job = queue.claim()
        while job is not None and job.kind == "analyze_game":  # analysis jobs queued by the first import
            queue.complete(job, {"skipped": "not under test"})
            job = queue.claim()
        assert job is not None and job.kind == "import_chesscom"
        result = handle_import_chesscom(job)
        queue.complete(job, result)
        return result

    assert run_import() == {"fetched": 3, "eligible": 2, "excluded": 1}  # the Chess960 game is excluded
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Game).where(Game.source == "chesscom")) == 2
        run = db.scalars(select(ImportRun).where(ImportRun.provider == "chesscom")).one()
        assert run.state == "succeeded" and run.username == "hikaru"

    run_import()  # importing again must not duplicate games
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Game).where(Game.source == "chesscom")) == 2
