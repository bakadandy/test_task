from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from app.models import EventAction, RequestStatus, SourceType


class _CamelModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        from_attributes=True,
    )


# --- Request bodies ---

class CreateApprovalRequestBody(_CamelModel):
    source_type: SourceType
    source_id: str = Field(..., min_length=1)
    title: str = Field(..., min_length=1, max_length=512)
    description: Optional[str] = None
    reviewer_user_ids: list[str] = Field(..., min_length=1)


class ApproveBody(_CamelModel):
    comment: Optional[str] = None


class RejectBody(_CamelModel):
    reason: str = Field(..., min_length=1)


class CancelBody(_CamelModel):
    reason: str = Field(..., min_length=1)


# --- Response bodies ---

class AuditEventOut(_CamelModel):
    id: str
    actor_user_id: str
    action: EventAction
    comment: Optional[str] = None
    reason: Optional[str] = None
    created_at: datetime


class ApprovalRequestOut(_CamelModel):
    id: str
    workspace_id: str
    source_type: SourceType
    source_id: str
    title: str
    description: Optional[str] = None
    status: RequestStatus
    reviewer_user_ids: list[str]
    created_by: str
    created_at: datetime
    updated_at: datetime
    audit_events: list[AuditEventOut] = []


class ApprovalRequestListOut(BaseModel):
    items: list[ApprovalRequestOut]
    total: int
    page: int
    limit: int

    def to_json_dict(self) -> dict:
        return {
            "items": [i.model_dump(by_alias=True, mode="json") for i in self.items],
            "total": self.total,
            "page": self.page,
            "limit": self.limit,
        }
