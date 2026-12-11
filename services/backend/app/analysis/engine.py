"""Engine adapter. The rest of the code depends on the small `Evaluator` protocol, not on Stockfish,
so tests can use a fake evaluator and run in milliseconds without an engine installed."""

from dataclasses import dataclass, field
from typing import Protocol

import chess
import chess.engine

MATE_CP = 100_000  # mate scores are converted to a huge number for comparisons, but stored separately


class EngineUnavailable(RuntimeError):
    pass


@dataclass
class MoveEval:
    cp: int  # from the perspective of the side to move BEFORE the move
    mate: int | None  # +N = mate in N for that side, -N = getting mated, None = no mate found
    pv: list[chess.Move] = field(default_factory=list)  # principal variation, starts with the move


class Evaluator(Protocol):
    name: str
    limits: dict

    def eval_move(self, board: chess.Board, move: chess.Move) -> MoveEval: ...

    def eval_best(self, board: chess.Board) -> MoveEval: ...


class StockfishEvaluator:
    """One long-lived UCI subprocess per worker process; restarted if it dies."""

    def __init__(self, path: str, threads: int, hash_mb: int, depth: int, time_s: float):
        self.path = path
        self.threads = threads
        self.hash_mb = hash_mb
        self.limit = chess.engine.Limit(depth=depth, time=time_s)
        self.limits = {"depth": depth, "time_s": time_s, "threads": threads, "hash_mb": hash_mb}
        self._engine: chess.engine.SimpleEngine | None = None
        self.name = "stockfish"

    def _get(self) -> chess.engine.SimpleEngine:
        if self._engine is None:
            try:
                # Stockfish can take longer to answer its initial UCI handshake
                # in a resource-constrained Compose worker than it does in the
                # long-running API/worker containers.
                self._engine = chess.engine.SimpleEngine.popen_uci(self.path, timeout=60)
            except (FileNotFoundError, chess.engine.EngineError, TimeoutError) as exc:
                raise EngineUnavailable(str(exc)) from exc
            self._engine.configure({"Threads": self.threads, "Hash": self.hash_mb})
            self.name = self._engine.id.get("name", "stockfish")
        return self._engine

    def eval_move(self, board: chess.Board, move: chess.Move) -> MoveEval:
        """Score of one specific move (the engine searches only that move at the root)."""
        return self._analyse(board, [move])

    def eval_best(self, board: chess.Board) -> MoveEval:
        """Score of the engine's own best move; pv[0] is that move."""
        return self._analyse(board, None)

    def _analyse(self, board: chess.Board, root_moves: list[chess.Move] | None) -> MoveEval:
        # Pass the FULL board (with move history) so the engine knows about repetitions.
        try:
            info = self._get().analyse(board, self.limit, root_moves=root_moves)
        except (chess.engine.EngineTerminatedError, chess.engine.EngineError) as exc:
            self.close()
            raise EngineUnavailable(str(exc)) from exc
        score = info["score"].pov(board.turn)
        return MoveEval(cp=score.score(mate_score=MATE_CP), mate=score.mate(), pv=list(info.get("pv", root_moves or [])))

    def close(self) -> None:
        if self._engine is not None:
            try:
                self._engine.quit()
            except Exception:
                pass
            self._engine = None
