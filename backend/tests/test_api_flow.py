def test_login_and_health(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"
    response = client.post("/api/v1/auth/login", json={"email": "admin@proxymanager.com", "password": "Admin@123456"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    me = client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert "super_admin" in me.json()["user"]["roles"]


def test_unauthorized(client):
    assert client.get("/api/v1/nodes").status_code == 401


def test_create_text_source_and_refresh(client, auth_headers):
    sample = "vless://11111111-2222-3333-4444-555555555555@example.com:443?security=tls&sni=example.com#Node-A\n"
    created = client.post(
        "/api/v1/sources",
        json={"name": "test-source", "source_type": "text", "content": sample},
        headers=auth_headers,
    )
    assert created.status_code == 200, created.text
    source_id = created.json()["id"]
    refresh = client.post(f"/api/v1/sources/{source_id}/refresh", headers=auth_headers)
    assert refresh.status_code == 202
    job_id = refresh.json()["job_id"]

    import time

    for _ in range(50):
        job = client.get(f"/api/v1/jobs/{job_id}", headers=auth_headers).json()
        if job["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.1)
    assert job["status"] == "succeeded", job
    nodes = client.get("/api/v1/nodes", headers=auth_headers).json()
    assert nodes["total"] == 1
    assert nodes["items"][0]["name"] == "Node-A"
    assert "credential_ciphertext" not in nodes["items"][0]


def test_duplicate_import_does_not_duplicate_nodes(client, auth_headers):
    sample = "trojan://pwd@example.com:443?sni=example.com#Dup\n"
    sid = client.post("/api/v1/sources", json={"name": "dup", "source_type": "text", "content": sample}, headers=auth_headers).json()["id"]
    for _ in range(2):
        job_id = client.post(f"/api/v1/sources/{sid}/refresh", headers=auth_headers).json()["job_id"]
        import time

        for _ in range(50):
            job = client.get(f"/api/v1/jobs/{job_id}", headers=auth_headers).json()
            if job["status"] in {"succeeded", "failed"}:
                break
            time.sleep(0.1)
    nodes = client.get("/api/v1/nodes", headers=auth_headers).json()
    assert nodes["total"] == 1

