"""Application lifecycle endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import record_event
from app.auth import Actor, get_actor, require_roles
from app.database import get_db
from app.models import Application, ApplicationStatus, Document
from app.schemas import (
    ApplicationCreate,
    ApplicationList,
    ApplicationRead,
    ApplicationUpdate,
    ReviewRequest,
    Role,
)

router = APIRouter(prefix="/applications", tags=["applications"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentActor = Annotated[Actor, Depends(get_actor)]
StudentActor = Annotated[Actor, Depends(require_roles(Role.STUDENT))]
ReviewerActor = Annotated[
    Actor,
    Depends(require_roles(Role.REVIEWER, Role.ADMIN)),
]


def get_application_or_404(
    db: Session,
    application_id: int,
    *,
    for_update: bool = False,
) -> Application:
    statement = select(Application).where(Application.id == application_id)
    if for_update:
        statement = statement.with_for_update()
    application = db.scalar(statement)
    if application is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Application not found",
        )
    return application


def ensure_can_view(application: Application, actor: Actor) -> None:
    if actor.role is Role.STUDENT and application.student_id != actor.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students can only access their own applications",
        )


@router.post("", response_model=ApplicationRead, status_code=status.HTTP_201_CREATED)
def create_application(
    payload: ApplicationCreate,
    db: DbSession,
    actor: StudentActor,
) -> Application:
    application = Application(student_id=actor.id, **payload.model_dump())
    db.add(application)
    db.flush()
    record_event(
        db,
        actor=actor,
        action="application.created",
        entity_type="application",
        entity_id=application.id,
        details={"status": application.status.value},
    )
    db.commit()
    db.refresh(application)
    return application


@router.get("", response_model=ApplicationList)
def list_applications(
    db: DbSession,
    actor: CurrentActor,
    application_status: Annotated[
        ApplicationStatus | None,
        Query(alias="status"),
    ] = None,
    student_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ApplicationList:
    filters = []
    if actor.role is Role.STUDENT:
        filters.append(Application.student_id == actor.id)
    elif student_id:
        filters.append(Application.student_id == student_id)
    if application_status is not None:
        filters.append(Application.status == application_status)

    total = db.scalar(select(func.count(Application.id)).where(*filters)) or 0
    items = db.scalars(
        select(Application)
        .where(*filters)
        .order_by(Application.created_at.desc(), Application.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return ApplicationList(items=list(items), total=total, limit=limit, offset=offset)


@router.get("/{application_id}", response_model=ApplicationRead)
def get_application(
    application_id: int,
    db: DbSession,
    actor: CurrentActor,
) -> Application:
    application = get_application_or_404(db, application_id)
    ensure_can_view(application, actor)
    return application


@router.patch("/{application_id}", response_model=ApplicationRead)
def update_application(
    application_id: int,
    payload: ApplicationUpdate,
    db: DbSession,
    actor: CurrentActor,
) -> Application:
    application = get_application_or_404(db, application_id, for_update=True)
    ensure_can_view(application, actor)
    if actor.role is not Role.ADMIN and application.student_id != actor.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not allowed")
    if application.status is not ApplicationStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft applications can be edited",
        )
    changes = payload.model_dump(exclude_none=True)
    for field, value in changes.items():
        setattr(application, field, value)
    record_event(
        db,
        actor=actor,
        action="application.updated",
        entity_type="application",
        entity_id=application.id,
        details={"fields": sorted(changes)},
    )
    db.commit()
    db.refresh(application)
    return application


@router.post("/{application_id}/submit", response_model=ApplicationRead)
def submit_application(
    application_id: int,
    db: DbSession,
    actor: StudentActor,
) -> Application:
    application = get_application_or_404(db, application_id, for_update=True)
    ensure_can_view(application, actor)
    if application.status is not ApplicationStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only draft applications can be submitted",
        )
    document_count = db.scalar(
        select(func.count(Document.id)).where(Document.application_id == application.id)
    )
    if not document_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Attach at least one document before submitting",
        )
    application.status = ApplicationStatus.SUBMITTED
    record_event(
        db,
        actor=actor,
        action="application.submitted",
        entity_type="application",
        entity_id=application.id,
        details={"document_count": document_count},
    )
    db.commit()
    db.refresh(application)
    return application


@router.post("/{application_id}/review", response_model=ApplicationRead)
def review_application(
    application_id: int,
    payload: ReviewRequest,
    db: DbSession,
    actor: ReviewerActor,
) -> Application:
    application = get_application_or_404(db, application_id, for_update=True)
    allowed_transitions = {
        ApplicationStatus.SUBMITTED: {
            ApplicationStatus.UNDER_REVIEW,
            ApplicationStatus.APPROVED,
            ApplicationStatus.REJECTED,
        },
        ApplicationStatus.UNDER_REVIEW: {
            ApplicationStatus.APPROVED,
            ApplicationStatus.REJECTED,
        },
    }
    allowed = allowed_transitions.get(application.status, set())
    if payload.status not in allowed:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot move application from {application.status.value} "
                f"to {payload.status.value}"
            ),
        )
    if payload.status is ApplicationStatus.APPROVED:
        unverified_count = db.scalar(
            select(func.count(Document.id)).where(
                Document.application_id == application.id,
                Document.is_verified.is_(False),
            )
        )
        if unverified_count:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="All attached documents must be verified before approval",
            )
    previous_status = application.status
    application.status = payload.status
    record_event(
        db,
        actor=actor,
        action="application.reviewed",
        entity_type="application",
        entity_id=application.id,
        details={
            "from": previous_status.value,
            "to": application.status.value,
        },
    )
    db.commit()
    db.refresh(application)
    return application
