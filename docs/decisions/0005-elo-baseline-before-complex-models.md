# ADR 0005: An Elo baseline before complex models

Date: 2026-12-05 (records the decision taken in P11) · Status: accepted

## Context
Practice should pick puzzles that are challenging but usually solvable, and the Progress page should show an honest measure of skill per concept. With few users and few attempts each, there is not enough data to train or validate a learned model, and an opaque model would be hard to explain or debug.

## Decision
Each player gets a provisional Elo rating per concept (`app/learning/elo.py`, `elo-v1`):
- P(solve) = 1 / (1 + 10^((puzzle_rating − player_rating) / 400)).
- K = 40 for the first 10 attempts, then 20. Only a first-try, no-hint solve counts as a success.
- The selector aims for P(solve) = 0.70 and explores at 0.50 15% of the time. It widens the rating window from ±75 up to ±1200 when no puzzle fits (`selector.py`).
- Every session saves `rating_before`, `predicted_p`, `selection_reason` and `model_version`, so predictions can later be checked for calibration.
- A rating is updated exactly once per session, guarded by a conditional update.

## Alternatives considered
- Logistic regression or knowledge tracing: possibly better, but there is no data to fit it yet. It is planned as stretch step S6, to be compared offline against this baseline on the saved predictions.
- No adaptivity (random puzzles): simpler, but too easy or too hard puzzles teach little.

## Consequences
- The model is cheap, explainable in one sentence, and easy to test (4 unit tests pin its numbers).
- Ratings are a local scale: the UI calls them provisional practice ratings and never compares them to Lichess or FIDE ratings.
- Blind assessment (theme hidden, no hints) is reported separately from labelled practice, because the two measure different things.
- Any replacement model must beat this baseline on the logged predictions before it ships.
