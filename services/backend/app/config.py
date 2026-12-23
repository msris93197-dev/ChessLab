"""Application settings, read from environment variables (and a local .env file in development).

Every value that differs between your laptop and production lives here, never hard-coded elsewhere.
"""

from functools import lru_cache

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+psycopg://chesslab:chesslab@localhost:5433/chesslab"
    allowed_origins: str = "http://localhost:5180"  # comma-separated list
    session_ttl_days: int = 30

    # Engine / analysis budgets (resource controls, not accuracy guarantees)
    stockfish_path: str = "/usr/games/stockfish"
    engine_threads: int = 1
    engine_hash_mb: int = 32
    analysis_depth: int = 14
    analysis_time_s: float = 0.5
    max_candidates_per_position: int = 3
    max_mistakes_checked: int = 12  # P16.05: mistakes per game checked for a named tactic (blunders first)
    # P16.08: which pieces may fork. A piece type whose measured precision misses the ADR 0007 bar is removed here
    # (environment variable FORK_PIECES, comma-separated) and the Methodology page says so.
    # Queen removed after P16.08 (precision 40-60% on 5 reports; evaluation/RESULTS.md Part 3).
    fork_pieces: str = "pawn,knight,bishop,rook,king"
    # P16.13: concepts whose measured precision misses the ADR 0007 bar (environment variable DISABLED_DETECTORS,
    # comma-separated, e.g. "skewer,discovered_attack"). Neither the missed nor the allowed direction is reported.
    # discovered_attack switched off after P16.13 (wrong reports in both runs, fewer than 10; evaluation/RESULTS.md Part 4).
    disabled_detectors: str = "discovered_attack"

    # Imports
    max_import_games: int = 200
    max_pgn_bytes: int = 2_000_000
    provider_user_agent: str = "ChessLab portfolio project (+https://github.com/msris93197-dev/ChessLab)"

    # Optional GitHub sign-in (P15.13). Empty client id = sign-in hidden. The secret lives only in the API's
    # environment (Render), never in a VITE_ variable: anything VITE_ is shipped to every browser.
    github_client_id: str = ""
    github_client_secret: SecretStr = SecretStr("")
    auth_redirect_url: str = "http://localhost:5180/auth/callback"  # the frontend page GitHub sends people back to

    # Queue
    job_lease_seconds: int = 60
    worker_poll_seconds: float = 1.0
    # Free hosting (added in P6.10): Render has no free background workers, so the API can work the queue itself.
    run_worker_in_api: bool = False

    # Optional LLM rewording (stretch phase S3)
    llm_rewording_enabled: bool = False
    anthropic_model: str = "claude-opus-5-5"

    log_level: str = "INFO"

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, v: str) -> str:
        # Render/Heroku give "postgres://" or "postgresql://"; SQLAlchemy needs to know the driver.
        if v.startswith("postgres://"):
            v = "postgresql://" + v[len("postgres://") :]
        if v.startswith("postgresql://"):
            v = "postgresql+psycopg://" + v[len("postgresql://") :]
        return v

    @property
    def github_enabled(self) -> bool:
        return bool(self.github_client_id and self.github_client_secret.get_secret_value())

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
