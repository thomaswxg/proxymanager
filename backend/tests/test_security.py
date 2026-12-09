def test_portal_routes_are_versioned(client, auth_headers):
    sample = "trojan://pwd@example.com:443?sni=example.com#PortalNode\n"
    source = client.post(
        "/api/v1/sources",
        json={"name": "portal-src", "source_type": "text", "content": sample},
        headers=auth_headers,
    ).json()
    import time

    job_id = client.post(f"/api/v1/sources/{source['id']}/refresh", headers=auth_headers).json()["job_id"]
    for _ in range(50):
        job = client.get(f"/api/v1/jobs/{job_id}", headers=auth_headers).json()
        if job["status"] in {"succeeded", "failed"}:
            break
        time.sleep(0.1)

    plan = client.post(
        "/api/v1/plans",
        json={"name": "Portal Plan", "duration_days": 30, "amount_minor": 990, "status": "active"},
        headers=auth_headers,
    ).json()
    users = client.get("/api/v1/users", headers=auth_headers).json()["items"]
    demo = next(u for u in users if u["email"] == "demo@proxymanager.com")
    grant = client.post(
        "/api/v1/subscriptions/grant",
        json={"user_id": demo["id"], "plan_id": plan["id"]},
        headers=auth_headers,
    )
    assert grant.status_code == 200

    login = client.post("/api/v1/auth/login", json={"email": "demo@proxymanager.com", "password": "Demo@123456"})
    demo_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    overview = client.get("/api/v1/portal/overview", headers=demo_headers)
    assert overview.status_code == 200, overview.text
    assert overview.json()["node_count"] == 1

    token = client.post("/api/v1/portal/tokens", headers=demo_headers).json()["token"]
    output = client.get(f"/api/v1/sub/{token}?fmt=clash")
    assert output.status_code == 200
    assert "PortalNode" in output.text


def test_unauthorized_user_cannot_read_admin_nodes(client, auth_headers):
    login = client.post("/api/v1/auth/login", json={"email": "demo@proxymanager.com", "password": "Demo@123456"})
    demo_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/v1/nodes", headers=demo_headers).status_code == 403
