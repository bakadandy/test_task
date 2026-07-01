from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import events
from app.models import (
    ApprovalRequest,
    AuditEvent,
    EventAction,
    RequestStatus,
    TERMINAL_STATUSES,
)
from app.schemas import ApproveBody, CancelBody, CreateApprovalRequestBody, RejectBody


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def create_request(
    db: Session,
    workspace_id: str,
    body: CreateApprovalRequestBody,
    created_by: str,
    idempotency_key: Optional[str],
) -> tuple[ApprovalRequest, bool]:
    """Returns (request, was_created). was_created=False on idempotent replay."""
    if idempotency_key:
        existing = (
            db.query(ApprovalRequest)
            .filter(
                ApprovalRequest.workspace_id == workspace_id,
                ApprovalRequest.idempotency_key == idempotency_key,
            )
            .first()
        )
        if existing:
            return existing, False

    req = ApprovalRequest(
        workspace_id=workspace_id,
        source_type=body.source_type,
        source_id=body.source_id,
        title=body.title,
        description=body.description,
        reviewer_user_ids=body.reviewer_user_ids,
        idempotency_key=idempotency_key,
        created_by=created_by,
    )
    db.add(req)
    db.flush()  # get ID before adding audit event

    db.add(AuditEvent(
        request_id=req.id,
        workspace_id=workspace_id,
        actor_user_id=created_by,
        action=EventAction.created,
    ))

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # Lost race on unique idempotency key — return the winner
        if idempotency_key:
            existing = (
                db.query(ApprovalRequest)
                .filter(
                    ApprovalRequest.workspace_id == workspace_id,
                    ApprovalRequest.idempotency_key == idempotency_key,
                )
                .first()
            )
            if existing:
                return existing, False
        raise

    db.refresh(req)
    events.publish(events.DomainEvent(
        event_type="approval_request.created",
        workspace_id=workspace_id,
        request_id=req.id,
        actor_user_id=created_by,
        source_type=req.source_type.value,
        source_id=req.source_id,
        status=req.status.value,
    ))
    return req, True


def list_requests(
    db: Session,
    workspace_id: str,
    page: int,
    limit: int,
) -> tuple[list[ApprovalRequest], int]:
    q = db.query(ApprovalRequest).filter(ApprovalRequest.workspace_id == workspace_id)
    total = q.count()
    items = (
        q.order_by(ApprovalRequest.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    return items, total


def get_request(db: Session, workspace_id: str, request_id: str) -> ApprovalRequest:
    req = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.workspace_id == workspace_id,
            ApprovalRequest.id == request_id,
        )
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found")
    return req


def _guard_terminal(req: ApprovalRequest) -> None:
    if req.status in TERMINAL_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Request is already in terminal state '{req.status.value}'",
        )


def _apply_decision(
    db: Session,
    req: ApprovalRequest,
    new_status: RequestStatus,
    action: EventAction,
    actor_user_id: str,
    comment: Optional[str] = None,
    reason: Optional[str] = None,
) -> ApprovalRequest:
    _guard_terminal(req)
    req.status = new_status
    req.updated_at = _utcnow()
    db.add(AuditEvent(
        request_id=req.id,
        workspace_id=req.workspace_id,
        actor_user_id=actor_user_id,
        action=action,
        comment=comment,
        reason=reason,
    ))
    db.commit()
    db.refresh(req)
    events.publish(events.DomainEvent(
        event_type=f"approval_request.{action.value}",
        workspace_id=req.workspace_id,
        request_id=req.id,
        actor_user_id=actor_user_id,
        source_type=req.source_type.value,
        source_id=req.source_id,
        status=req.status.value,
    ))
    return req


def approve(
    db: Session,
    workspace_id: str,
    request_id: str,
    actor_user_id: str,
    body: ApproveBody,
) -> ApprovalRequest:
    req = get_request(db, workspace_id, request_id)
    return _apply_decision(
        db, req, RequestStatus.approved, EventAction.approved,
        actor_user_id, comment=body.comment,
    )


def reject(
    db: Session,
    workspace_id: str,
    request_id: str,
    actor_user_id: str,
    body: RejectBody,
) -> ApprovalRequest:
    req = get_request(db, workspace_id, request_id)
    return _apply_decision(
        db, req, RequestStatus.rejected, EventAction.rejected,
        actor_user_id, reason=body.reason,
    )


def cancel(
    db: Session,
    workspace_id: str,
    request_id: str,
    actor_user_id: str,
    body: CancelBody,
) -> ApprovalRequest:
    req = get_request(db, workspace_id, request_id)
    return _apply_decision(
        db, req, RequestStatus.cancelled, EventAction.cancelled,
        actor_user_id, reason=body.reason,
    )
