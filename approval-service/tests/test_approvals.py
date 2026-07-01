from __future__ import annotations

import pytest
from tests.conftest import auth, VALID_BODY

WS = "ws_test"
BASE = f"/api/v1/workspaces/{WS}/approval-requests"


# --- creation ---

def test_create_returns_201(client, event_pub):
    resp = client.post(BASE, json=VALID_BODY, headers=auth(WS))
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "pending"
    assert data["workspaceId"] == WS
    assert data["sourceType"] == "publication"
    assert data["reviewerUserIds"] == ["usr_1", "usr_2"]
    assert "idempotencyKey" not in data

    assert len(event_pub.events) == 1
    assert event_pub.events[0].event_type == "approval_request.created"


def test_idempotency_key_prevents_duplicate(client):
    headers = {**auth(WS), "Idempotency-Key": "key-abc"}
    r1 = client.post(BASE, json=VALID_BODY, headers=headers)
    r2 = client.post(BASE, json=VALID_BODY, headers=headers)
    assert r1.status_code == 201
    assert r2.status_code == 200
    assert r1.json()["id"] == r2.json()["id"]


def test_no_idempotency_key_allows_duplicates(client):
    r1 = client.post(BASE, json=VALID_BODY, headers=auth(WS))
    r2 = client.post(BASE, json=VALID_BODY, headers=auth(WS))
    assert r1.json()["id"] != r2.json()["id"]


# --- listing ---

def test_list_returns_own_workspace_only(client):
    client.post(BASE, json=VALID_BODY, headers=auth(WS))

    other = "ws_other"
    client.post(
        f"/api/v1/workspaces/{other}/approval-requests",
        json=VALID_BODY,
        headers=auth(other),
    )

    resp = client.get(BASE, headers=auth(WS))
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert all(item["workspaceId"] == WS for item in data["items"])


def test_list_pagination(client):
    for _ in range(5):
        client.post(BASE, json=VALID_BODY, headers=auth(WS))

    resp = client.get(BASE + "?page=1&limit=3", headers=auth(WS))
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 5
    assert len(data["items"]) == 3
    assert data["page"] == 1
    assert data["limit"] == 3


# --- single get ---

def test_get_request(client):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    resp = client.get(f"{BASE}/{req_id}", headers=auth(WS))
    assert resp.status_code == 200
    assert resp.json()["id"] == req_id


def test_get_wrong_workspace_returns_404(client):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    other = "ws_other"
    resp = client.get(
        f"/api/v1/workspaces/{other}/approval-requests/{req_id}",
        headers=auth(other),
    )
    assert resp.status_code == 404


def test_get_nonexistent_returns_404(client):
    resp = client.get(f"{BASE}/nonexistent-id", headers=auth(WS))
    assert resp.status_code == 404


# --- decisions ---

def test_approve(client, event_pub):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    resp = client.post(f"{BASE}/{req_id}/approve", json={"comment": "LGTM"}, headers=auth(WS))
    assert resp.status_code == 200
    assert resp.json()["status"] == "approved"
    assert any(e.event_type == "approval_request.approved" for e in event_pub.events)


def test_reject(client, event_pub):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    resp = client.post(f"{BASE}/{req_id}/reject", json={"reason": "Off-brand tone"}, headers=auth(WS))
    assert resp.status_code == 200
    assert resp.json()["status"] == "rejected"


def test_cancel(client, event_pub):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    resp = client.post(f"{BASE}/{req_id}/cancel", json={"reason": "Draft removed"}, headers=auth(WS))
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"


# --- terminal state enforcement ---

def test_approve_then_reject_is_409(client):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    client.post(f"{BASE}/{req_id}/approve", json={"comment": "OK"}, headers=auth(WS))
    resp = client.post(f"{BASE}/{req_id}/reject", json={"reason": "Too late"}, headers=auth(WS))
    assert resp.status_code == 409


def test_reject_then_cancel_is_409(client):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    client.post(f"{BASE}/{req_id}/reject", json={"reason": "Brand"}, headers=auth(WS))
    resp = client.post(f"{BASE}/{req_id}/cancel", json={"reason": "Also cancel"}, headers=auth(WS))
    assert resp.status_code == 409


def test_cancel_then_approve_is_409(client):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    client.post(f"{BASE}/{req_id}/cancel", json={"reason": "Removed"}, headers=auth(WS))
    resp = client.post(f"{BASE}/{req_id}/approve", json={}, headers=auth(WS))
    assert resp.status_code == 409


# --- audit trail ---

def test_audit_trail_records_actors(client):
    creator_headers = auth(WS, user_id="creator_1")
    reviewer_headers = auth(WS, user_id="reviewer_2")

    req_id = client.post(BASE, json=VALID_BODY, headers=creator_headers).json()["id"]
    client.post(f"{BASE}/{req_id}/approve", json={"comment": "OK"}, headers=reviewer_headers)

    trail = client.get(f"{BASE}/{req_id}", headers=auth(WS)).json()["auditEvents"]
    assert len(trail) == 2
    assert trail[0]["action"] == "created"
    assert trail[0]["actorUserId"] == "creator_1"
    assert trail[1]["action"] == "approved"
    assert trail[1]["actorUserId"] == "reviewer_2"
    assert trail[1]["comment"] == "OK"


# --- auth ---

def test_missing_auth_header_returns_401(client):
    resp = client.post(BASE, json=VALID_BODY)
    assert resp.status_code == 401


def test_wrong_workspace_in_token_returns_403(client):
    resp = client.post(BASE, json=VALID_BODY, headers=auth("ws_other"))
    assert resp.status_code == 403


def test_missing_action_returns_403(client):
    resp = client.post(BASE, json=VALID_BODY, headers=auth(WS, actions=["approval:read"]))
    assert resp.status_code == 403


def test_decide_requires_decide_action(client):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    restricted = auth(WS, actions=["approval:read", "approval:create"])
    resp = client.post(f"{BASE}/{req_id}/approve", json={}, headers=restricted)
    assert resp.status_code == 403


def test_cancel_requires_cancel_action(client):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    restricted = auth(WS, actions=["approval:read", "approval:create"])
    resp = client.post(f"{BASE}/{req_id}/cancel", json={"reason": "x"}, headers=restricted)
    assert resp.status_code == 403


# --- validation ---

def test_create_missing_required_field_returns_422(client):
    body = {k: v for k, v in VALID_BODY.items() if k != "sourceType"}
    resp = client.post(BASE, json=body, headers=auth(WS))
    assert resp.status_code == 422


def test_reject_without_reason_returns_422(client):
    req_id = client.post(BASE, json=VALID_BODY, headers=auth(WS)).json()["id"]
    resp = client.post(f"{BASE}/{req_id}/reject", json={}, headers=auth(WS))
    assert resp.status_code == 422


def test_event_payload_has_no_sensitive_fields(client, event_pub):
    client.post(BASE, json=VALID_BODY, headers=auth(WS))
    evt = event_pub.events[0].to_dict()
    forbidden = {"token", "email", "secret", "password", "key", "signed_url", "provider"}
    assert not any(f in k.lower() for k in evt for f in forbidden)
