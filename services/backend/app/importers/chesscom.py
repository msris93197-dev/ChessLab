"""Chess.com Published-Data API (https://www.chess.com/news/view/published-data-api).

Games are grouped in monthly archives. We walk archives newest-first, one request at a time,
and stop as soon as we have enough games. Only api.chess.com URLs are ever fetched.
"""

import time
from collections.abc import Iterator
from datetime import datetime, timezone

import httpx

from app.importers.lichess import ProviderGame
from app.jobs.queue import PermanentError, RetryableError

ARCHIVES_URL = "https://api.chess.com/pub/player/{username}/games/archives"
ALLOWED_PREFIX = "https://api.chess.com/pub/player/"


def _get(client: httpx.Client, url: str) -> dict:
    try:
        response = client.get(url)
    except httpx.TimeoutException as exc:
        raise RetryableError("PROVIDER_TIMEOUT", str(exc)) from exc
    except httpx.TransportError as exc:
        raise RetryableError("PROVIDER_NETWORK", str(exc)) from exc
    if response.status_code in (404, 410):  # 410: the account was closed
        raise PermanentError("USER_NOT_FOUND", "Chess.com user not found.")
    if response.status_code == 403:
        raise PermanentError("PROVIDER_FORBIDDEN", "Chess.com refused the request.")
    if response.status_code == 429:
        raise RetryableError("PROVIDER_RATE_LIMITED", "Chess.com asked us to slow down.", retry_after_s=120)
    if response.status_code >= 500:
        raise RetryableError("PROVIDER_UNAVAILABLE", f"Chess.com returned {response.status_code}.")
    response.raise_for_status()
    return response.json()


def fetch_raw(username: str, max_games: int, user_agent: str) -> Iterator[dict]:
    with httpx.Client(timeout=httpx.Timeout(20.0, read=60.0), headers={"User-Agent": user_agent}) as client:
        archives = _get(client, ARCHIVES_URL.format(username=username.lower())).get("archives", [])
        count = 0
        for url in reversed(archives):  # newest month first
            if not url.startswith(ALLOWED_PREFIX):
                continue  # never follow a URL we did not expect
            for game in reversed(_get(client, url).get("games", [])):
                yield game
                count += 1
                if count >= max_games:
                    return
            time.sleep(0.5)  # serial and polite


def normalize(raw: dict, username: str) -> ProviderGame | None:
    if raw.get("rules") != "chess" or not raw.get("pgn"):
        return None  # variants (chess960, bughouse...) are out of scope
    white = raw.get("white", {}).get("username", "")
    black = raw.get("black", {}).get("username", "")
    color = "white" if white.lower() == username.lower() else "black" if black.lower() == username.lower() else None
    source_id = raw.get("uuid") or raw.get("url", "").rsplit("/", 1)[-1]
    end = raw.get("end_time")
    return ProviderGame(
        source_game_id=source_id,
        pgn=raw["pgn"],
        player_color=color,
        time_control=raw.get("time_class"),
        played_at=datetime.fromtimestamp(end, tz=timezone.utc) if end else None,
    )
