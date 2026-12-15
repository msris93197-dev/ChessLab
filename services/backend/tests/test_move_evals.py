"""P16.03: storing the browser's move scores (ADR 0007). The rules are pinned with the same numbers as the browser's
copy (apps/web/src/game/moveClasses.test.ts), computed separately from the formulas in the ADR."""

import pytest

from app.analysis.move_classes import Score, classify_move, game_accuracy, move_accuracy, win_percent, winning_chances

# 1. e4 f6 2. d4 g5?? 3. Qh5#: White to move after 2...g5 has mate in one.
GAME = '[White "me"]\n[Black "Stockfish"]\n[Result "1-0"]\n\n1. e4 f6 2. d4 g5 3. Qh5# 1-0\n'
BEST = ["e2e4", "e7e5", "d2d4", "e7e5", "d1h5"]


def cp(value: int) -> dict:
    return {"cp": value}


def mate(value: int) -> dict:
    return {"mate": value}


def body(scores: list[dict] | None = None, best: list[str] | None = None, **extra) -> dict:
    """One score per position (6 positions for 5 moves), from White's view."""
    scores = scores or [cp(30), cp(25), cp(60), cp(-40), mate(1), mate(0)]
    best = best or BEST
    plies = [{"ply": i, "before": scores[i], "after": scores[i + 1], "best_uci": best[i]} for i in range(len(best))]
    return {"engine": "stockfish.js 19.0.1 lite", "search_limit": {"depth": 14}, "plies": plies, **extra}


@pytest.fixture
def game(client, auth):
    headers = auth()
    game_id = client.post("/v1/games", json={"pgn": GAME, "player_color": "white"}, headers=headers).json()["game_id"]
    return game_id, headers


def put(client, game, payload):
    game_id, headers = game
    return client.put(f"/v1/games/{game_id}/move-evals", json=payload, headers=headers)


# --- the rules ---------------------------------------------------------------------------------------------------


def test_winning_chances_match_the_adr():
    assert winning_chances(0) == 0
    assert winning_chances(100) == pytest.approx(0.182052, abs=1e-6)
    assert win_percent(300) == pytest.approx(75.1126, abs=1e-4)
    assert win_percent(5000) == win_percent(1000) == pytest.approx(97.5447, abs=1e-4)


def test_move_class_thresholds_and_mate_rules():
    c, m = (lambda v: Score(cp=v)), (lambda v: Score(mate=v))
    assert [classify_move(c(0), c(x), True) for x in (-54, -55, -110, -111, -168, -169)] == [
        None, "inaccuracy", "inaccuracy", "mistake", "mistake", "blunder"]  # fmt: skip
    assert classify_move(c(0), c(169), False) == "blunder"  # Black's view
    assert classify_move(c(0), m(3), False) == "blunder"  # mate created
    assert classify_move(c(-800), m(-2), True) == "mistake"
    assert classify_move(m(2), c(1200), True) == "inaccuracy"  # mate lost, still winning
    assert classify_move(m(2), m(-4), True) == "blunder"
    assert classify_move(m(2), m(4), True) is None  # mate delayed
    assert classify_move(m(1), m(0), True) is None  # delivered mate


def test_accuracy_matches_the_adr():
    assert move_accuracy(50, 40) == pytest.approx(64.5798, abs=1e-4)
    blunder = game_accuracy([Score(cp=v) for v in (20, -300, -300, -300, -300)], True)
    assert blunder["white"] == pytest.approx(39.1942, abs=1e-4) and blunder["black"] == 100
    longer = [20, 30, 25, 35, 30, 40, 35, 45, 40, 50, 45, 600, -200, -200, -150, -160, -100, -120, -110, -130, -120,
              -125, -140]  # fmt: skip
    acc = game_accuracy([Score(cp=v) for v in longer], True)
    assert acc["white"] == pytest.approx(98.8176, abs=1e-4)
    assert acc["black"] == pytest.approx(95.7089, abs=1e-4)


# --- the endpoint ------------------------------------------------------------------------------------------------


def test_scores_are_stored_and_the_server_computes_classes(client, game):
    response = put(client, game, body())
    assert response.status_code == 200, response.text
    data = response.json()
    assert [p["san"] for p in data["plies"]] == ["e4", "f6", "d4", "g5", "Qh5#"]
    assert [p["color"] for p in data["plies"]] == ["white", "black", "white", "black", "white"]
    assert data["plies"][3]["class"] == "blunder"  # 2...g5?? allows mate in one
    assert data["plies"][4] == {
        "ply": 4, "color": "white", "san": "Qh5#", "uci": "d1h5", "before": {"cp": None, "mate": 1},
        "after": {"cp": None, "mate": 0}, "best_uci": "d1h5", "best_score": {"cp": None, "mate": 1}, "class": None,
        "checked": False, "tactic": None,
    }  # fmt: skip
    assert data["source"] == "browser" and data["search_limit"] == {"depth": 14}
    assert data["accuracy"]["black"] < data["accuracy"]["white"]

    game_id, headers = game
    again = client.get(f"/v1/games/{game_id}/move-evals", headers=headers)
    assert again.status_code == 200 and again.json() == data


def test_a_class_sent_by_the_browser_is_refused(client, game):
    payload = body()
    payload["plies"][3]["class"] = None  # the browser does not get to decide
    assert put(client, game, payload).status_code == 422


def test_resubmission_replaces_the_whole_set(client, game):
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import MoveEval

    assert put(client, game, body()).json()["plies"][2]["class"] == "inaccuracy"  # 2. d4: +60 -> -40
    calmer = body([cp(30), cp(25), cp(60), cp(55), mate(1), mate(0)], search_limit={"depth": 16})
    data = put(client, game, calmer).json()
    assert data["search_limit"] == {"depth": 16}
    assert data["plies"][2]["class"] is None  # +60 -> +55 now
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(MoveEval)) == 5
        assert {row.search_limit["depth"] for row in db.scalars(select(MoveEval))} == {16}


@pytest.mark.parametrize(
    "payload, message",
    [
        (body(best=BEST[:4]), "Expected one entry for each of the game's 5 moves"),
        ({**body(), "plies": body()["plies"][::-1]}, "in order"),
        (body(best=["e2e4", "e7e5", "d2d4", "a1a8", "d1h5"]), "Move 4: best move a1a8 is not legal"),
        (body([cp(30), cp(25), cp(60), cp(-40), mate(1), cp(900)]), "mate 0 must be given exactly when"),
        (body([mate(0), cp(25), cp(60), cp(-40), mate(1), mate(0)]), "Move 1: the position before a move cannot be checkmate"),
    ],
)
def test_invalid_scores_are_rejected(client, game, payload, message):
    response = put(client, game, payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_MOVE_EVALS"
    assert message in response.json()["error"]["message"]


def test_inconsistent_neighbouring_scores_are_rejected(client, game):
    payload = body()
    payload["plies"][1]["after"] = cp(999)  # ply 2's "before" still says 60
    response = put(client, game, payload)
    assert response.status_code == 422
    assert "differs from the score before the next move" in response.json()["error"]["message"]


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p["plies"][0].update(before={"cp": 20_000}),  # out of bounds
        lambda p: p["plies"][0].update(before={"cp": 1, "mate": 2}),  # both
        lambda p: p["plies"][0].update(before={}),  # neither
        lambda p: p["plies"][0].update(best_uci="e2e4e"),  # not UCI
        lambda p: p.update(search_limit={"depth": 99}),
        lambda p: p.update(engine=""),
    ],
)
def test_malformed_bodies_are_rejected(client, game, change):
    payload = body()
    change(payload)
    assert put(client, game, payload).status_code == 422


def test_other_guests_get_404(client, auth, game):
    game_id, _ = game
    stranger = auth()
    assert client.put(f"/v1/games/{game_id}/move-evals", json=body(), headers=stranger).status_code == 404
    assert client.get(f"/v1/games/{game_id}/move-evals", headers=stranger).status_code == 404


def test_reading_before_any_scores_is_404(client, game):
    game_id, headers = game
    response = client.get(f"/v1/games/{game_id}/move-evals", headers=headers)
    assert response.status_code == 404 and response.json()["error"]["code"] == "MOVE_EVALS_NOT_FOUND"


def test_oversized_bodies_are_refused(client, game):
    game_id, headers = game
    padded = {**body(), "engine": "x" * 250_000}
    response = client.put(f"/v1/games/{game_id}/move-evals", json=padded, headers=headers)
    assert response.status_code == 413 and response.json()["error"]["code"] == "BODY_TOO_LARGE"


def test_rate_limited(client, game):
    statuses = [put(client, game, body()).status_code for _ in range(31)]
    assert statuses[:30] == [200] * 30 and statuses[30] == 429


def test_delete_my_data_removes_move_scores(client, game):
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import MoveEval

    assert put(client, game, body()).status_code == 200
    _, headers = game
    assert client.delete("/v1/me/data", headers=headers).status_code == 204
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(MoveEval)) == 0


def test_the_games_list_says_which_games_are_scored(client, game):
    """P16.06: the browser asks the list which games still need move scores."""
    game_id, headers = game
    assert [g["moves_scored"] for g in client.get("/v1/games", headers=headers).json()] == [False]
    assert client.get(f"/v1/games/{game_id}", headers=headers).json()["moves_scored"] is False
    assert put(client, game, body()).status_code == 200
    assert [g["moves_scored"] for g in client.get("/v1/games", headers=headers).json()] == [True]
    assert client.get(f"/v1/games/{game_id}", headers=headers).json()["moves_scored"] is True
