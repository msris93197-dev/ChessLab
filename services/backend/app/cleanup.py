"""Data-retention housekeeping:  python -m app.cleanup   (the worker also runs it once an hour)

* Deletes guests whose sliding 30-day expiry has passed (ON DELETE CASCADE removes their data).
* Marks practice sessions left open for 2+ days as abandoned (they never update ratings).
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, update

from app.db import SessionLocal
from app.models import PracticeSession, Visitor

log = logging.getLogger("chesslab.cleanup")


def run() -> dict:
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        visitors = db.execute(delete(Visitor).where(Visitor.expires_at < now)).rowcount
        abandoned = db.execute(
            update(PracticeSession)
            .where(PracticeSession.state == "active", PracticeSession.started_at < now - timedelta(days=2))
            .values(state="abandoned")
        ).rowcount
        db.commit()
    summary = {"expired_visitors_deleted": visitors, "practice_sessions_abandoned": abandoned}
    log.info("cleanup %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level="INFO")
    print(run())
