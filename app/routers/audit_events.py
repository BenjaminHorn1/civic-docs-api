"""Administrative audit search endpoint."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import Actor, require_roles
from app.database import get_db
from app.models import AuditEvent
from app.schemas import AuditEventList, Role

router = APIRouter(prefix="/audit-events", tags=["audit"])
DbSession = Annotated[Session, Depends(get_db)]
AdminActor = Annotated[Actor, Depends(require_roles(Role.ADMIN))]


@router.get("", response_model=AuditEventList)
def list_audit_events(
    db: DbSession,
    _actor: AdminActor,
    action: str | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    actor_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AuditEventList:
    filters = []
    if action:
        filters.append(AuditEvent.action == action)
    if entity_type:
        filters.append(AuditEvent.entity_type == entity_type)
    if entity_id is not None:
        filters.append(AuditEvent.entity_id == entity_id)
    if actor_id:
        filters.append(AuditEvent.actor_id == actor_id)
    total = db.scalar(select(func.count(AuditEvent.id)).where(*filters)) or 0
    items = db.scalars(
        select(AuditEvent)
        .where(*filters)
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return AuditEventList(items=list(items), total=total, limit=limit, offset=offset)
