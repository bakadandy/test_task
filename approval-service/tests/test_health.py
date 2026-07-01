def test_health(client):
    assert client.get("/health").status_code == 200


def test_ready(client):
    resp = client.get("/ready")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ready"
