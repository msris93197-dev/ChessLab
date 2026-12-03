"""Provisional per-concept rating. Interpretable, cheap, and a baseline that fancier models must beat."""

import math

MODEL_VERSION = "elo-v1"
DEFAULT_RATING = 1500.0
PROVISIONAL_ATTEMPTS = 10
TARGET_SUCCESS = 0.70  # tunable product choice: "challenging but usually solvable"


def expected_score(concept_rating: float, puzzle_rating: float) -> float:
    """P(solve) = 1 / (1 + 10 ** ((puzzle_rating - concept_rating) / 400))"""
    return 1.0 / (1.0 + 10 ** ((puzzle_rating - concept_rating) / 400.0))


def k_factor(attempts: int) -> float:
    # Move fast while we know little about the player, then settle down.
    return 40.0 if attempts < PROVISIONAL_ATTEMPTS else 20.0


def updated_rating(concept_rating: float, attempts: int, puzzle_rating: float, success: bool) -> float:
    expected = expected_score(concept_rating, puzzle_rating)
    return concept_rating + k_factor(attempts) * ((1.0 if success else 0.0) - expected)


def target_puzzle_rating(concept_rating: float, target_p: float = TARGET_SUCCESS) -> float:
    """Inverse of expected_score: the puzzle rating at which P(solve) == target_p."""
    return concept_rating + 400.0 * math.log10(1.0 / target_p - 1.0)


def is_provisional(attempts: int) -> bool:
    return attempts < PROVISIONAL_ATTEMPTS
