"""
Auth stub for local development.

Token format: Bearer <base64(JSON)>
JSON shape: {"workspace_id": "ws_1", "user_id": "usr_1", "actions": ["approval:read", ...]}

No signature verification — swap this module for a real JWT/JWKS validator in production.
"""
from __future__ import annotations

import base64
import json
from typing import Optional

from fastapi import Header, HTTPException, status
from pydantic import BaseModel


class AuthContext(BaseModel):
    workspace_id: str
    user_id: str
    actions: list[str]


def _decode(token: str) -> AuthContext:
    try:
        padded = token + "=" * (-len(token) % 4)
        payload = json.loads(base64.b64decode(padded).decode())
        return AuthContext(
            workspace_id=payload["workspace_id"],
            user_id=payload["user_id"],
            actions=payload.get("actions", []),
        )
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid auth token")


def get_auth_context(authorization: Optional[str] = Header(None)) -> AuthContext:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization header required",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Use: Authorization: Bearer <token>",
        )
    return _decode(parts[1])


def require_action(ctx: AuthContext, action: str, workspace_id: str) -> None:
    if ctx.workspace_id != workspace_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token workspace does not match path workspace",
        )
    if action not in ctx.actions:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Action '{action}' is not permitted",
        )
