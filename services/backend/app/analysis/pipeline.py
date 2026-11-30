"""Stub analysis pipeline (P6.05). P8 replaces this whole file with the real fork-finding pipeline.

games.py (P6.05) needs PIPELINE_VERSION and handlers.py (P6.10) needs analyze_game, but the real
pipeline needs modules from P8. This stub lets P6 run end to end: every game gets a run with no findings.
The version is deliberately NOT "forks-v1": once P8 sets PIPELINE_VERSION = "forks-v1", games saved
during P6 and P7 get a new analysis job instead of keeping these empty stub results.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

PIPELINE_VERSION = "stub-v0"


@dataclass
class AnalysisResult:
    findings: list[dict] = field(default_factory=list)
    positions_total: int = 0
    positions_analyzed: int = 0
    complete: bool = True


def analyze_game(
    initial_fen: str,
    moves_uci: list[str],
    player_color: str,
    evaluator: Any,
    should_continue: Callable[[int, int], bool] = lambda done, total: True,
    max_candidates: int = 3,
) -> AnalysisResult:
    """No findings yet: the real search for forks arrives in P8."""
    return AnalysisResult()
