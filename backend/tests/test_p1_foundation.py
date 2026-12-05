"""Phase P1 tests: health, auth lifecycle, token rotation, RBAC/ownership, signed storage security."""

from fastapi.testclient import TestClient

from app.core.security import sign_storage_token
from app.services.storage import get_storage_service


def _register(client: TestClient, email: str, password: str = "StrongPass123!", name: str = "Creator One"):
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "full_name": name},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_health_endpoint(client: TestClient):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["capabilities"]["ffmpeg"] is True
    assert body["capabilities"]["ffprobe"] is True


def test_auth_register_login_refresh_rotation_and_logout(client: TestClient):
    reg = _register(client, "alpha@clipforge.dev")
    access1 = reg["access_token"]
    refresh1 = reg["refresh_token"]

    # Duplicate email fails cleanly
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "alpha@clipforge.dev", "password": "StrongPass123!", "full_name": "Dup"},
    )
    assert dup.status_code == 409

    # Me endpoint requires valid token
    assert client.get("/api/v1/auth/me").status_code == 401
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access1}"})
    assert me.status_code == 200
    assert me.json()["user"]["email"] == "alpha@clipforge.dev"

    # Refresh rotates tokens
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert ref.status_code == 200
    refresh2 = ref.json()["refresh_token"]
    assert refresh2 != refresh1

    # Replaying old refresh token revokes active tokens and rejects
    replay = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert replay.status_code == 401
    revoked_next = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh2})
    assert revoked_next.status_code == 401

    # Fresh login works
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "alpha@clipforge.dev", "password": "StrongPass123!"},
    )
    assert login.status_code == 200
    access2 = login.json()["access_token"]
    refresh3 = login.json()["refresh_token"]

    # Logout invalidates refresh3
    out = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh3},
        headers={"Authorization": f"Bearer {access2}"},
    )
    assert out.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": refresh3}).status_code == 401


def test_password_reset_and_account_deletion(client: TestClient):
    _register(client, "reset@clipforge.dev", "OldPass123!")
    req = client.post("/api/v1/auth/password-reset/request", json={"email": "reset@clipforge.dev"})
    assert req.status_code == 200
    token = req.json()["dev_reset_token"]

    conf = client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "NewStrongPass99!"},
    )
    assert conf.status_code == 200

    # Old password rejected, new password succeeds
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "reset@clipforge.dev", "password": "OldPass123!"},
        ).status_code
        == 401
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "reset@clipforge.dev", "password": "NewStrongPass99!"},
    )
    assert login.status_code == 200
    access = login.json()["access_token"]

    # Account deletion requires confirmation + password
    del_resp = client.request(
        "DELETE",
        "/api/v1/auth/me",
        json={"password": "NewStrongPass99!", "confirmation": "DELETE"},
        headers={"Authorization": f"Bearer {access}"},
    )
    assert del_resp.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"}).status_code == 401


def test_project_crud_and_cross_tenant_isolation(client: TestClient):
    user_a = _register(client, "usera@clipforge.dev")
    user_b = _register(client, "userb@clipforge.dev")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    hdr_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    created = client.post(
        "/api/v1/projects",
        json={"title": "Podcast Ep 12", "description": "Founder interview", "default_language": "en"},
        headers=hdr_a,
    )
    assert created.status_code == 201
    pid = created.json()["id"]

    # User A sees project
    listed_a = client.get("/api/v1/projects", headers=hdr_a)
    assert listed_a.status_code == 200
    assert len(listed_a.json()) == 1

    # User B cannot see, fetch, modify, or delete User A's project
    assert len(client.get("/api/v1/projects", headers=hdr_b).json()) == 0
    assert client.get(f"/api/v1/projects/{pid}", headers=hdr_b).status_code == 403
    assert client.patch(f"/api/v1/projects/{pid}", json={"title": "Stolen"}, headers=hdr_b).status_code == 403
    assert client.delete(f"/api/v1/projects/{pid}", headers=hdr_b).status_code == 403

    # User A can rename, archive, filter, and delete
    upd = client.patch(
        f"/api/v1/projects/{pid}",
        json={"title": "Podcast Ep 12 Final", "status": "archived"},
        headers=hdr_a,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "archived"
    assert len(client.get("/api/v1/projects?status=active", headers=hdr_a).json()) == 0
    assert len(client.get("/api/v1/projects?status=archived", headers=hdr_a).json()) == 1

    deleted = client.delete(f"/api/v1/projects/{pid}", headers=hdr_a)
    assert deleted.status_code == 200
    assert client.get(f"/api/v1/projects/{pid}", headers=hdr_a).status_code == 404


def test_private_storage_path_traversal_and_signed_urls(client: TestClient):
    storage = get_storage_service()
    key = "workspaces/ws1/media/sample.txt"
    storage.put_bytes(key, b"hello-clipforge-private-media")

    # Traversal rejected
    try:
        storage.resolve_path("../../etc/passwd")
        assert False, "Expected ValueError on path traversal"
    except ValueError:
        pass

    # Valid signed token works
    signed_url = storage.create_signed_url(key, user_id="u1", ttl_seconds=60)
    resp = client.get(signed_url)
    assert resp.status_code == 200
    assert resp.content == b"hello-clipforge-private-media"

    # Byte range request works (HTML5 video seeking)
    rng = client.get(signed_url, headers={"Range": "bytes=0-4"})
    assert rng.status_code == 206
    assert rng.content == b"hello"

    # Expired token rejected
    expired_tok = sign_storage_token(key, user_id="u1", ttl_seconds=-10)
    assert client.get(f"/api/v1/storage/signed/{expired_tok}").status_code == 403

    # Tampered token rejected
    assert client.get(signed_url + "tamper").status_code == 403
