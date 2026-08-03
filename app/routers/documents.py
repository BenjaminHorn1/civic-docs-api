"""Document metadata endpoints.

The service stores synthetic metadata and a storage pointer, not file bytes or PII.
"""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit import record_event
from app.auth import Actor, get_actor, require_roles
from app.database import get_db
from app.models import Application, ApplicationStatus, Document
from app.routers.applications import ensure_can_view, get_application_or_404
from app.schemas import DocumentCreate, DocumentList, DocumentRead, Role

router = APIRouter(tags=["documents"])
DbSession = Annotated[Session, Depends(get_db)]
CurrentActor = Annotated[Actor, Depends(get_actor)]
StudentActor = Annotated[Actor, Depends(require_roles(Role.STUDENT))]
ReviewerActor = Annotated[
    Actor,
    Depends(require_roles(Role.REVIEWER, Role.ADMIN)),
]


def get_locked_document_and_application_or_404(
    db: Session,
    document_id: int,
) -> tuple[Document, Application]:
    """Lock parent before reloading/locking its document.

    The initial scalar lookup only discovers the lock key. The document is queried
    again after the application lock is held so a request never mutates an instance
    that became stale while it was waiting for another transaction.
    """

    application_id = db.scalar(
        select(Document.application_id).where(Document.id == document_id)
    )
    if application_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    application = get_application_or_404(db, application_id, for_update=True)
    document = db.scalar(
        select(Document).where(Document.id == document_id).with_for_update()
    )
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    return document, application


@router.post(
    "/applications/{application_id}/documents",
    response_model=DocumentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_document(
    application_id: int,
    payload: DocumentCreate,
    db: DbSession,
    actor: StudentActor,
) -> Document:
    application = get_application_or_404(db, application_id, for_update=True)
    ensure_can_view(application, actor)
    if application.status is not ApplicationStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Documents can only be attached to draft applications",
        )
    storage_key = f"applications/{application.id}/{uuid4().hex}_{payload.original_name}"
    document = Document(
        application_id=application.id,
        uploader_id=actor.id,
        storage_key=storage_key,
        **payload.model_dump(),
    )
    db.add(document)
    db.flush()
    record_event(
        db,
        actor=actor,
        action="document.created",
        entity_type="document",
        entity_id=document.id,
        details={
            "application_id": application.id,
            "document_type": document.document_type,
        },
    )
    db.commit()
    db.refresh(document)
    return document


@router.get(
    "/applications/{application_id}/documents",
    response_model=DocumentList,
)
def list_documents(
    application_id: int,
    db: DbSession,
    actor: CurrentActor,
    document_type: str | None = None,
    verified: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> DocumentList:
    application = get_application_or_404(db, application_id)
    ensure_can_view(application, actor)
    filters = [Document.application_id == application.id]
    if document_type:
        filters.append(Document.document_type == document_type.strip().lower())
    if verified is not None:
        filters.append(Document.is_verified.is_(verified))
    total = db.scalar(select(func.count(Document.id)).where(*filters)) or 0
    items = db.scalars(
        select(Document)
        .where(*filters)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return DocumentList(items=list(items), total=total, limit=limit, offset=offset)


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_document(
    document_id: int,
    db: DbSession,
    actor: StudentActor,
) -> Response:
    document, application = get_locked_document_and_application_or_404(db, document_id)
    ensure_can_view(application, actor)
    if application.status is not ApplicationStatus.DRAFT:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Documents can only be removed from draft applications",
        )
    db.delete(document)
    record_event(
        db,
        actor=actor,
        action="document.deleted",
        entity_type="document",
        entity_id=document.id,
        details={"application_id": application.id},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/documents/{document_id}/verify",
    response_model=DocumentRead,
    summary="Verify document metadata during active review",
    responses={
        status.HTTP_409_CONFLICT: {
            "description": "The application is not in an active review state",
        }
    },
)
def verify_document(
    document_id: int,
    db: DbSession,
    actor: ReviewerActor,
) -> Document:
    """Verify metadata only while its application is submitted or under review."""

    document, application = get_locked_document_and_application_or_404(db, document_id)
    active_review_states = {
        ApplicationStatus.SUBMITTED,
        ApplicationStatus.UNDER_REVIEW,
    }
    if application.status not in active_review_states:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Documents can only be verified while the application is "
                "submitted or under_review"
            ),
        )
    if document.is_verified:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document is already verified",
        )
    document.is_verified = True
    document.verified_by = actor.id
    record_event(
        db,
        actor=actor,
        action="document.verified",
        entity_type="document",
        entity_id=document.id,
        details={"application_id": application.id},
    )
    db.commit()
    db.refresh(document)
    return document
