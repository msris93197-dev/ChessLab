"""Lichess game export (https://lichess.org/api#tag/Games/operation/apiGamesUser).

Lichess asks clients to make ONE request at a time and to wait a full minute after a 429.
The response is NDJSON (one JSON object per line), streamed, so we can stop early.
"""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone

import httpx

from app.jobs.queue import PermanentError, RetryableError

EXPORT_URL = "https://lichess.org/api/games/user/{username}"
STANDARD_PERFS = "ultraBullet,bullet,blitz,rapid,classical,correspondence"


@dataclass
class ProviderGame:
    source_game_id: str
    pgn: str
    player_color: str | None
    time_control: str | None
    played_at: datetime | None


def fetch_raw(username: str, max_games: int, user_agent: str) -> Iterator[dict]:
    params = {
        "max": max_games,
        "pgnInJson": "true",
        "moves": "true",
        "clocks": "false",
        "evals": "false",
        "opening": "false",
        "finished": "true",
        "perfType": STANDARD_PERFS,
    }
    headers = {"User-Agent": user_agent, "Accept": "application/x-ndjson"}
    try:
        with httpx.Client(timeout=httpx.Timeout(20.0, read=60.0), headers=headers) as client:
            # username was validated against ^[A-Za-z0-9_-]{2,30}$ at the API boundary
            with client.stream("GET", EXPORT_URL.format(username=username), params=params) as response:
                if response.status_code == 404:
                    raise PermanentError("USER_NOT_FOUND", f"Lichess user {username!r} does not exist.")
                if response.status_code == 429:
                    raise RetryableError("PROVIDER_RATE_LIMITED", "Lichess asked us to slow down.", retry_after_s=90)
                if response.status_code >= 500:
                    raise RetryableError("PROVIDER_UNAVAILABLE", f"Lichess returned {response.status_code}.")
                response.raise_for_status()
                for line in response.iter_lines():
                    if line.strip():
                        yield json.loads(line)
    except httpx.TimeoutException as exc:
        raise RetryableError("PROVIDER_TIMEOUT", str(exc)) from exc
    except httpx.TransportError as exc:
        raise RetryableError("PROVIDER_NETWORK", str(exc)) from exc


def normalize(raw: dict, username: str) -> ProviderGame | None:
    """Returns None for games we do not support (variants, unfinished, no PGN)."""
    if raw.get("variant") != "standard" or raw.get("status") in ("created", "started") or not raw.get("pgn"):
        return None
    players = raw.get("players", {})
    white = players.get("white", {}).get("user", {}).get("name", "")
    black = players.get("black", {}).get("user", {}).get("name", "")
    color = "white" if white.lower() == username.lower() else "black" if black.lower() == username.lower() else None
    created = raw.get("createdAt")
    return ProviderGame(
        source_game_id=raw["id"],
        pgn=raw["pgn"],
        player_color=color,
        time_control=raw.get("speed"),
        played_at=datetime.fromtimestamp(created / 1000, tz=timezone.utc) if created else None,
    )
