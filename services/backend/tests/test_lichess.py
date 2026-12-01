"""Lichess importer tests that run OFFLINE: they read a saved API response, so CI never calls Lichess."""

import json
from datetime import datetime, timezone
from pathlib import Path

from app.domain.pgn import parse_single
from app.importers import lichess

FIXTURE = Path(__file__).parent / "fixtures" / "lichess_game.ndjson"


def load_raw() -> dict:
    # NDJSON = one JSON object per line; the fixture holds one real game from the export API.
    return json.loads(FIXTURE.read_text(encoding="utf-8").splitlines()[0])


def test_normalize_real_game():
    game = lichess.normalize(load_raw(), "DrNykterstein")
    assert game is not None
    assert game.source_game_id == "L07dBpjM"
    assert game.player_color == "black"
    assert game.time_control == "blitz"
    assert game.played_at == datetime(2026, 11, 25, 19, 54, 1, 790000, tzinfo=timezone.utc)


def test_player_colour_ignores_case_and_unknown_names():
    raw = load_raw()
    assert lichess.normalize(raw, "budanov_aleksandr").player_color == "white"
    assert lichess.normalize(raw, "someone_else").player_color is None


def test_unsupported_games_are_skipped():
    raw = load_raw()
    assert lichess.normalize({**raw, "variant": "chess960"}, "DrNykterstein") is None
    assert lichess.normalize({**raw, "status": "started"}, "DrNykterstein") is None
    assert lichess.normalize({**raw, "pgn": ""}, "DrNykterstein") is None


def test_fixture_pgn_passes_our_validation():
    parsed = parse_single(lichess.normalize(load_raw(), "DrNykterstein").pgn)
    assert parsed.ply_count == 80
    assert parsed.result == "0-1"
