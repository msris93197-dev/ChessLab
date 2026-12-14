"""End-to-end API behaviour against a real database.

P3.15 added the first two tests; P6.07 adds the games, jobs and queue tests. The rest of the manual's
test_api.py (the review check, practice and delete-my-data) is added in the phases that build those features.
"""

import threading

from app.jobs import queue

GAME = '[White "me"]\n[Black "Stockfish"]\n[Result "1-0"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n'


def test_health(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").status_code == 200


def test_private_routes_need_a_token(client):
    response = client.get("/v1/games")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_save_game_is_idempotent_and_queues_one_job(client, auth):
    headers = auth()
    body = {"pgn": GAME, "player_color": "white"}
    first = client.post("/v1/games", json=body, headers=headers).json()
    second = client.post("/v1/games", json=body, headers=headers).json()  # double click
    assert first == second
    assert len(client.get("/v1/games", headers=headers).json()) == 1


def test_illegal_pgn_is_rejected(client, auth):
    response = client.post("/v1/games", json={"pgn": "1. e4 e5 2. Ke3 *", "player_color": "white"}, headers=auth())
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_PGN"


def test_game_lost_on_time_is_saved(client, auth):
    """P15.12: the Play clock ends a game as a loss on time; the server keeps the result and the Termination header."""
    headers = auth()
    pgn = (
        '[White "You"]\n[Black "stockfish-wasm-casual"]\n[Result "0-1"]\n[TimeControl "300"]\n'
        '[Termination "time forfeit"]\n\n1. e4 e5 2. Nf3 Nc6 0-1\n'
    )
    created = client.post("/v1/games", json={"pgn": pgn, "player_color": "white"}, headers=headers)
    assert created.status_code == 201
    game = client.get(f"/v1/games/{created.json()['game_id']}", headers=headers).json()
    assert game["result"] == "0-1"
    assert '[Termination "time forfeit"]' in game["pgn"]
    assert game["ply_count"] == 4


def test_other_guests_cannot_read_my_game(client, auth):
    alice, bob = auth(), auth()
    created = client.post("/v1/games", json={"pgn": GAME, "player_color": "white"}, headers=alice).json()
    assert client.get(f"/v1/games/{created['game_id']}", headers=bob).status_code == 404
    assert client.get(f"/v1/jobs/{created['analysis_job_id']}", headers=bob).status_code == 404
    assert client.get(f"/v1/games/{created['game_id']}/review", headers=bob).status_code == 404
    assert client.get(f"/v1/games/{created['game_id']}/review", headers=alice).status_code == 200


def test_two_workers_never_claim_the_same_job():
    from app.db import SessionLocal

    with SessionLocal() as db:
        for i in range(30):
            queue.enqueue(db, kind="noop", payload={"i": i})
        db.commit()
    claimed: list[int] = []
    lock = threading.Lock()

    def worker():
        while (job := queue.claim()) is not None:
            with lock:
                claimed.append(job.id)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(claimed) == 30
    assert len(set(claimed)) == 30  # SKIP LOCKED: no job delivered twice


def test_stale_worker_cannot_overwrite(client, auth):
    headers = auth()
    client.post("/v1/games", json={"pgn": GAME, "player_color": "white"}, headers=headers)
    job = queue.claim()
    stale = queue.ClaimedJob(**{**job.__dict__, "attempts": job.attempts - 1})
    assert queue.complete(stale, {"x": 1}) is False
    assert queue.complete(job, {"x": 1}) is True


def test_cancel_queued_job(client, auth):
    headers = auth()
    created = client.post("/v1/games", json={"pgn": GAME, "player_color": "white"}, headers=headers).json()
    response = client.post(f"/v1/jobs/{created['analysis_job_id']}/cancel", headers=headers)
    assert response.json() == {"status": "cancelled"}
    assert queue.claim() is None


def test_cancelling_a_queued_import_frees_the_import_slot(client, auth):
    headers = auth()
    body = {"provider": "lichess", "username": "maia1", "max_games": 3}
    started = client.post("/v1/imports", json=body, headers=headers).json()  # no worker in tests: it stays queued
    assert client.post("/v1/imports", json=body, headers=headers).status_code == 429  # one import at a time
    assert client.post(f"/v1/jobs/{started['job_id']}/cancel", headers=headers).json() == {"status": "cancelled"}
    assert client.get(f"/v1/imports/{started['id']}", headers=headers).json()["state"] == "cancelled"
    assert client.post("/v1/imports", json=body, headers=headers).status_code == 202  # the user is not blocked


def test_chesscom_import_queues_its_own_job(client, auth):
    headers = auth()
    body = {"provider": "chesscom", "username": "hikaru", "max_games": 3}
    response = client.post("/v1/imports", json=body, headers=headers)
    assert response.status_code == 202
    assert response.json()["provider"] == "chesscom"
    job = queue.claim()  # no worker in tests: the job waits in the queue
    assert job is not None and job.kind == "import_chesscom"
    assert client.post("/v1/imports", json=body, headers=headers).status_code == 429  # same one-at-a-time limit


def test_unknown_import_provider_is_rejected(client, auth):
    body = {"provider": "chess24", "username": "someone", "max_games": 3}
    assert client.post("/v1/imports", json=body, headers=auth()).status_code == 422


def test_practice_flow_updates_rating_once(client, auth, fork_puzzle):
    headers = auth()
    session = client.post("/v1/practice/sessions", json={"concept": "knight_fork"}, headers=headers).json()
    assert "solution_uci" not in session  # the answer is never sent to the browser
    sid = session["session_id"]
    first = client.post(f"/v1/practice/sessions/{sid}/moves", json={"uci": "d5c7"}, headers=headers).json()
    assert first["outcome"] == "correct" and first["opponent_reply_uci"] == "e8d7"
    final = client.post(f"/v1/practice/sessions/{sid}/moves", json={"uci": "c7a8"}, headers=headers).json()
    assert final["outcome"] == "solved" and final["first_try_success"] is True
    again = client.post(f"/v1/practice/sessions/{sid}/moves", json={"uci": "c7a8"}, headers=headers)
    assert again.status_code == 409  # resubmitting cannot inflate the rating
    # P11.05 replaces this database check with GET /v1/progress.
    progress = client.get("/v1/progress", headers=headers).json()["concepts"][0]
    assert progress["rating_attempts"] == 1 and progress["practice"]["attempts"] == 1


def test_hanging_piece_session_uses_its_pool_and_own_rating(client, auth, hanging_puzzle):
    import uuid

    from app.db import SessionLocal
    from app.models import PracticeSession, Puzzle

    headers = auth()
    concepts = client.get("/v1/practice/concepts").json()
    assert {"knight_fork", "hanging_piece"} <= {c["concept"] for c in concepts}
    assert next(c["prompt"] for c in concepts if c["concept"] == "hanging_piece") == "Win the hanging piece."

    session = client.post("/v1/practice/sessions", json={"concept": "hanging_piece"}, headers=headers).json()
    assert session["concept"] == "hanging_piece"
    with SessionLocal() as db:
        practice = db.get(PracticeSession, uuid.UUID(session["session_id"]))
        assert db.get(Puzzle, practice.puzzle_id).id == hanging_puzzle

    result = client.post(f"/v1/practice/sessions/{session['session_id']}/moves", json={"uci": "a1a8"}, headers=headers).json()
    assert result["outcome"] == "solved"
    progress = client.get("/v1/progress", headers=headers).json()["concepts"]
    by_concept = {item["concept"]: item for item in progress}
    assert by_concept["hanging_piece"]["rating_attempts"] == 1
    assert by_concept["knight_fork"]["rating_attempts"] == 0
    assert by_concept["hanging_piece"]["rating"] != 1500
    assert by_concept["knight_fork"]["rating"] is None


def test_simultaneous_practice_starts_do_not_crash(client, auth, fork_puzzle):
    """Regression test: React StrictMode fires the start request twice at the same moment."""
    from concurrent.futures import ThreadPoolExecutor

    headers = auth()
    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(lambda _: client.post("/v1/practice/sessions", json={}, headers=headers).status_code, range(4)))
    assert set(codes) <= {201, 404}  # 404 = only one test puzzle exists and it is already taken
    assert 500 not in codes


def test_selector_logs_why_it_chose_the_puzzle(client, auth, fork_puzzle):
    import uuid

    from app.db import SessionLocal
    from app.models import PracticeSession

    headers = auth()
    sid = client.post("/v1/practice/sessions", json={"concept": "knight_fork"}, headers=headers).json()["session_id"]
    with SessionLocal() as db:
        s = db.get(PracticeSession, uuid.UUID(sid))
    assert s.rating_before == 1500.0  # a new player starts at the default rating
    assert 0.0 < s.predicted_p < 1.0
    assert s.selection_reason.startswith(("target_p70_window", "explore_p50_window"))
    assert s.model_version == "elo-v1"
    # The only test puzzle is in the practice pool: assessment mode must not use it.
    blind = client.post("/v1/practice/sessions", json={"mode": "assessment"}, headers=headers)
    assert blind.status_code == 404 and blind.json()["error"]["code"] == "NO_PUZZLE_AVAILABLE"


def test_assessment_never_reveals_the_concept(client, auth):
    from app.db import SessionLocal
    from app.models import Puzzle

    with SessionLocal() as db:
        db.add(
            Puzzle(
                id="TEST2",
                source_fen="4k3/r7/8/3N4/8/8/8/4K3 b - - 0 1",
                setup_uci="a7a8",
                playable_fen="r3k3/8/8/3N4/8/8/8/4K3 w - - 1 2",
                solution_uci=["d5c7", "e8d7", "c7a8"],
                rating=1400,
                rating_deviation=75,
                popularity=95,
                nb_plays=1000,
                themes=["fork"],
                concept="knight_fork",
                pool="assessment",
                game_url="https://lichess.org/test",
                dataset_version="test",
            )
        )
        db.commit()
    headers = auth()
    started = client.post("/v1/practice/sessions", json={"mode": "assessment"}, headers=headers)
    assert started.status_code == 201
    body = started.json()
    assert body["mode"] == "assessment" and body["concept"] is None
    sid = body["session_id"]
    assert client.get(f"/v1/practice/sessions/{sid}", headers=headers).json()["concept"] is None
    hint = client.post(f"/v1/practice/sessions/{sid}/hint", headers=headers)
    assert hint.status_code == 409 and hint.json()["error"]["code"] == "NO_HINTS_IN_ASSESSMENT"
    for uci in ("d5c7", "c7a8"):
        moved = client.post(f"/v1/practice/sessions/{sid}/moves", json={"uci": uci}, headers=headers)
        assert "knight" not in moved.text.lower()
    progress = client.get("/v1/progress", headers=headers).json()["concepts"][0]
    assert progress["assessment"]["attempts"] == 1 and progress["practice"]["attempts"] == 0


def test_delete_my_data(client, auth):
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import Game, Job, Visitor

    headers, other = auth(), auth()
    client.post("/v1/games", json={"pgn": GAME, "player_color": "white"}, headers=headers)
    client.post("/v1/games", json={"pgn": GAME, "player_color": "white"}, headers=other)
    assert client.delete("/v1/me/data", headers=headers).status_code == 204
    assert client.get("/v1/games", headers=headers).status_code == 401  # the token no longer works
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Visitor)) == 1  # only the other guest is left
        assert db.scalar(select(func.count()).select_from(Game)) == 1
        assert db.scalar(select(func.count()).select_from(Job)) == 1  # my queued analysis job is gone with me
    assert len(client.get("/v1/games", headers=other).json()) == 1  # other guests are untouched
