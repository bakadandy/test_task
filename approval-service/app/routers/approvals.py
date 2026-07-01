from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.auth import AuthContext, get_auth_context, require_action
from app.database import get_db
from app.schemas import (
    ApprovalRequestOut,
    ApprovalRequestListOut,
    ApproveBody,
    CancelBody,
    CreateApprovalRequestBody,
    RejectBody,
)
from app.services import approval as svc

router = APIRouter(
    prefix="/api/v1/workspaces/{workspace_id}/approval-requests",
    tags=["approvals"],
)


def _out(req, status_code: int = 200) -> JSONResponse:
    return JSONResponse(
        content=ApprovalRequestOut.model_validate(req).model_dump(by_alias=True, mode="json"),
        status_code=status_code,
    )


@router.post("")
def create_approval_request(
    workspace_id: str,
    body: CreateApprovalRequestBody,
    idempotency_key: Optional[str] = Header(None, alias="Idempotency-Key"),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> JSONResponse:
    require_action(auth, "approval:create", workspace_id)
    req, created = svc.create_request(db, workspace_id, body, auth.user_id, idempotency_key)
    return _out(req, status_code=201 if created else 200)


@router.get("")
def list_approval_requests(
    workspace_id: str,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> JSONResponse:
    require_action(auth, "approval:read", workspace_id)
    items, total = svc.list_requests(db, workspace_id, page, limit)
    out = ApprovalRequestListOut(items=items, total=total, page=page, limit=limit)
    return JSONResponse(content=out.to_json_dict())


@router.get("/{request_id}")
def get_approval_request(
    workspace_id: str,
    request_id: str,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> JSONResponse:
    require_action(auth, "approval:read", workspace_id)
    return _out(svc.get_request(db, workspace_id, request_id))


@router.post("/{request_id}/approve")
def approve_request(
    workspace_id: str,
    request_id: str,
    body: ApproveBody,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> JSONResponse:
    require_action(auth, "approval:decide", workspace_id)
    return _out(svc.approve(db, workspace_id, request_id, auth.user_id, body))


@router.post("/{request_id}/reject")
def reject_request(
    workspace_id: str,
    request_id: str,
    body: RejectBody,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> JSONResponse:
    require_action(auth, "approval:decide", workspace_id)
    return _out(svc.reject(db, workspace_id, request_id, auth.user_id, body))


@router.post("/{request_id}/cancel")
def cancel_request(
    workspace_id: str,
    request_id: str,
    body: CancelBody,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> JSONResponse:
    require_action(auth, "approval:cancel", workspace_id)
    return _out(svc.cancel(db, workspace_id, request_id, auth.user_id, body))
