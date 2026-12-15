"""rename knight_fork to fork (P16.07)

Revision ID: d0a20607c84b
Revises: 064e6c949cda
Create Date: 2026-12-14 17:08:47.203236

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d0a20607c84b"
down_revision: Union[str, Sequence[str], None] = "064e6c949cda"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Every table that stores a concept id. concept_ratings is keyed by (owner_id, concept): each player keeps their
# knight-fork rating as their fork rating, because no "fork" rows exist before this migration.
COLUMNS = [
    ("tactical_evidence", "concept"),
    ("puzzles", "concept"),
    ("practice_sessions", "concept"),
    ("concept_ratings", "concept"),
    ("move_evals", "tactic"),
]


def upgrade() -> None:
    """P16.07: one concept, "fork", for forks by every piece."""
    for table, column in COLUMNS:
        op.execute(f"UPDATE {table} SET {column} = 'fork' WHERE {column} = 'knight_fork'")


def downgrade() -> None:
    """Back to "knight_fork". Lossy: forks by other pieces are then also called knight forks; re-run the backfill."""
    for table, column in COLUMNS:
        op.execute(f"UPDATE {table} SET {column} = 'knight_fork' WHERE {column} = 'fork'")
