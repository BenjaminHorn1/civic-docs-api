"""Audit event recording helpers."""

from typing import Any

from sqlalchemy.orm import Session

from app.auth import Actor
from app.models import AuditEvent


def record_event(
    db: Session,
    *,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: int,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor_id=actor.id,
        actor_role=actor.role.value,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )
    db.add(event)
    return event
