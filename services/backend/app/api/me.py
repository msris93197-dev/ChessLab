from fastapi import APIRouter, Depends, Response
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Job, Visitor
from app.security import current_visitor

router = APIRouter(prefix="/v1/me", tags=["privacy"])


@router.delete("/data", status_code=204)
def delete_my_data(visitor: Visitor = Depends(current_visitor), db: Session = Depends(get_db)) -> Response:
    """Cancels owned work, then deletes the visitor; foreign keys with ON DELETE CASCADE remove the rest."""
    db.execute(
        update(Job)
        .where(Job.owner_id == visitor.id, Job.status.in_(("queued", "retry_wait", "running")))
        .values(cancel_requested=True)
    )
    db.execute(delete(Visitor).where(Visitor.id == visitor.id))
    db.commit()
    return Response(status_code=204)
