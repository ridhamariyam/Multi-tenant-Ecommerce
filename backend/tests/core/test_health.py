"""Liveness and readiness probes, and the endpoints removed as unsafe or dead."""

from __future__ import annotations


async def test_liveness_answers_without_dependencies(client):
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_health_says_which_commit_is_deployed(client, monkeypatch):
    from app.core.deployed import deployed

    monkeypatch.setenv("RAILWAY_GIT_COMMIT_SHA", "2b002dd0123456789abcdef0123456789abcdef0")
    monkeypatch.setenv("RAILWAY_DEPLOYMENT_ID", "dep-1")
    monkeypatch.delenv("GIT_COMMIT_SHA", raising=False)
    deployed.cache_clear()
    try:
        live = (await client.get("/health")).json()
        ready = (await client.get("/health/ready")).json()
    finally:
        deployed.cache_clear()

    assert live["commit"] == ready["commit"] == "2b002dd0123456789abcdef0123456789abcdef0"
    assert live["deployment"] == "dep-1"


async def test_health_commit_is_unknown_without_git_details(client, monkeypatch):
    from app.core.deployed import deployed

    for name in ("RAILWAY_GIT_COMMIT_SHA", "GIT_COMMIT_SHA", "RAILWAY_DEPLOYMENT_ID"):
        monkeypatch.delenv(name, raising=False)
    deployed.cache_clear()
    try:
        body = (await client.get("/health")).json()
    finally:
        deployed.cache_clear()

    assert body == {"status": "ok", "commit": "unknown"}


async def test_readiness_reports_a_dependency_that_is_down(client, monkeypatch):
    async def redis_down() -> bool:
        return False

    monkeypatch.setattr("app.main.redis_healthy", redis_down)

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["redis"] == "unavailable"


async def test_the_current_tenant_is_the_only_one_disclosed(client, tenant, other_tenant):
    current = await client.get("/api/v1/auth/tenant")
    listing = await client.get("/api/v1/auth/tenants")

    assert current.status_code == 200
    assert current.json()["data"]["slug"] == tenant.slug
    assert listing.status_code == 404


async def test_the_dead_staff_otp_route_is_gone(client, tenant):
    response = await client.post(
        "/api/v1/admin/auth/verify-otp",
        json={"verification_id": "00000000-0000-0000-0000-000000000000", "otp": "123456"},
    )

    assert response.status_code == 404
