"""Validated API input and output contracts."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models import ApplicationStatus


class Role(StrEnum):
    STUDENT = "student"
    REVIEWER = "reviewer"
    ADMIN = "admin"


class ApplicationCreate(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(default="", max_length=2_000)

    @field_validator("title", "description", mode="before")
    @classmethod
    def strip_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


class ApplicationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=120)
    description: str | None = Field(default=None, max_length=2_000)

    @field_validator("title", "description", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @model_validator(mode="after")
    def require_a_change(self) -> "ApplicationUpdate":
        if self.title is None and self.description is None:
            raise ValueError("At least one field must be provided")
        return self


class ApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: str
    title: str
    description: str
    status: ApplicationStatus
    created_at: datetime
    updated_at: datetime


class ApplicationList(BaseModel):
    items: list[ApplicationRead]
    total: int
    limit: int
    offset: int


class ReviewRequest(BaseModel):
    status: ApplicationStatus

    @field_validator("status")
    @classmethod
    def status_must_be_review_action(
        cls, value: ApplicationStatus
    ) -> ApplicationStatus:
        allowed = {
            ApplicationStatus.UNDER_REVIEW,
            ApplicationStatus.APPROVED,
            ApplicationStatus.REJECTED,
        }
        if value not in allowed:
            raise ValueError("Review status must be under_review, approved, or rejected")
        return value


class DocumentCreate(BaseModel):
    original_name: str = Field(min_length=3, max_length=180)
    document_type: str = Field(
        min_length=2,
        max_length=60,
        pattern=r"^[a-z0-9_]+$",
    )
    content_type: str
    size_bytes: int = Field(gt=0, le=10_000_000)
    checksum_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")

    @field_validator("original_name", mode="before")
    @classmethod
    def safe_filename(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if "/" in value or "\\" in value or value in {".", ".."}:
            raise ValueError("original_name must be a filename, not a path")
        return value

    @field_validator("document_type", mode="before")
    @classmethod
    def normalize_document_type(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return value.strip().lower().replace(" ", "_")

    @field_validator("content_type", mode="before")
    @classmethod
    def supported_content_type(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip().lower()
        allowed = {"application/pdf", "image/jpeg", "image/png"}
        if value not in allowed:
            raise ValueError(f"content_type must be one of: {', '.join(sorted(allowed))}")
        return value


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    uploader_id: str
    original_name: str
    document_type: str
    content_type: str
    size_bytes: int
    checksum_sha256: str
    storage_key: str
    is_verified: bool
    verified_by: str | None
    created_at: datetime


class DocumentList(BaseModel):
    items: list[DocumentRead]
    total: int
    limit: int
    offset: int


class AuditEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_id: str
    actor_role: str
    action: str
    entity_type: str
    entity_id: int
    details: dict
    created_at: datetime


class AuditEventList(BaseModel):
    items: list[AuditEventRead]
    total: int
    limit: int
    offset: int


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
