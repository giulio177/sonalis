import time

from app import main
from app.config import settings
from app.models.schemas import JellyfinPlaylist
from app.services.jellyfin_service import JellyfinService
from app.services.library_layout import title_key
from app.services.playlist_csv_service import PlaylistCSVService
from tests.conftest import make_session


# --- Healthcheck ---

def test_health_ok_when_music_dir_writable(app_env):
    res = app_env["client"].get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "healthy"
    assert body["jellyfin_configured"] is True


def test_health_503_when_music_dir_missing(app_env, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "MUSIC_OUTPUT_DIR", str(tmp_path / "does-not-exist"))
    res = app_env["client"].get("/api/health")
    assert res.status_code == 503


# --- Authentication & Sessions ---

def test_protected_routes_require_session(app_env):
    client = app_env["client"]
    assert client.get("/api/settings").status_code == 401
    assert client.get("/api/jellyfin/playlists").status_code == 401
    assert client.get("/api/library/import/folders").status_code == 401
    assert client.post("/api/library/health/scan").status_code == 401


def test_guest_cookie_and_bearer_restrictions(app_env):
    client = app_env["client"]

    # Browser guest session receives an HttpOnly cookie.
    res = client.post("/api/auth/guest")
    assert res.status_code == 200
    assert res.json()["user"]["is_guest"] is True
    assert "sonalis_session" in res.cookies

    # Native client receives a bearer token instead of a cookie.
    client.cookies.clear()
    native = client.post("/api/auth/guest", headers={"X-Sonalis-Client": "ios"})
    assert native.status_code == 200
    token = native.json()["session_token"]
    assert token

    # Guest cannot access Jellyfin library, downloaded index, or admin tools.
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/jellyfin/playlists", headers=headers).status_code == 403
    assert client.get("/api/library/downloaded", headers=headers).status_code == 403
    assert client.get("/api/library/import/folders", headers=headers).status_code == 403
    assert client.post("/api/library/health/scan", headers=headers).status_code == 403


def test_settings_and_admin_boundaries(app_env, monkeypatch):
    client = app_env["client"]
    user_token = make_session({"id": "user-1", "name": "Alice", "is_admin": False})
    admin_token = make_session({"id": "admin-1", "name": "Admin", "is_admin": True})

    # Regular user gets language + setup status only, never the Jellyfin API key.
    user_res = client.get("/api/settings", headers={"Authorization": f"Bearer {user_token}"})
    assert user_res.status_code == 200
    assert set(user_res.json().keys()) == {"language", "setup_completed"}

    # Regular user cannot change global settings or call admin endpoints.
    assert client.post(
        "/api/settings",
        json={"jellyfin_url": "http://evil.invalid"},
        headers={"Authorization": f"Bearer {user_token}"},
    ).status_code == 403
    assert client.get(
        "/api/admin/history/downloads",
        headers={"Authorization": f"Bearer {user_token}"},
    ).status_code == 403

    # Admin receives full configuration.
    admin_res = client.get("/api/settings", headers={"Authorization": f"Bearer {admin_token}"})
    assert admin_res.status_code == 200
    assert admin_res.json()["jellyfin_api_key"] == "test-api-key"

    # If Jellyfin revokes admin status, the middleware fails closed.
    main.ADMIN_ROLE_CHECK_CACHE.clear()
    async def demoted_users():
        return [{"id": "admin-1", "name": "Admin", "is_admin": False}]
    monkeypatch.setattr(JellyfinService, "get_users", staticmethod(demoted_users))
    assert client.get(
        "/api/library/import/folders",
        headers={"Authorization": f"Bearer {admin_token}"},
    ).status_code == 403


def test_logout_invalidates_session(app_env):
    client = app_env["client"]
    token = make_session({"id": "user-1", "name": "Alice", "is_admin": False})
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/api/auth/session", headers=headers).json()["authenticated"] is True
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/session", headers=headers).json()["authenticated"] is False


# --- Playlist Ownership & Permissions ---

def test_playlist_mutation_enforces_owner(app_env, monkeypatch):
    client = app_env["client"]
    alice_token = make_session({"id": "user-1", "name": "Alice", "is_admin": False})
    admin_token = make_session({"id": "admin-1", "name": "Admin", "is_admin": True})

    playlists = {
        "user-1": [
            JellyfinPlaylist(id="pl-alice", name="Alice Mix", item_count=1, owner_user_id="user-1"),
            JellyfinPlaylist(id="pl-bob", name="Bob Mix", item_count=1, owner_user_id="user-2"),
            JellyfinPlaylist(id="pl-unknown", name="Shared Mix", item_count=1, owner_user_id=None),
        ],
        "user-2": [
            JellyfinPlaylist(id="pl-bob", name="Bob Mix", item_count=1, owner_user_id="user-2"),
        ],
        "admin-1": [],
    }

    async def fake_get_playlists(user_id=None):
        return [p.model_copy() for p in playlists.get(user_id, [])]

    async def fake_owner_map(ids):
        return {}

    async def fake_add_items(playlist_id, item_ids, user_id=None):
        return {"added": len(item_ids), "playlist_id": playlist_id}

    monkeypatch.setattr(JellyfinService, "get_playlists", staticmethod(fake_get_playlists))
    monkeypatch.setattr(JellyfinService, "get_playlist_owner_map", staticmethod(fake_owner_map))
    monkeypatch.setattr(PlaylistCSVService, "add_tracks_to_playlist", staticmethod(fake_add_items))

    # Alice can add to her own playlist.
    ok = client.post(
        "/api/jellyfin/playlist/pl-alice/add-items",
        json={"item_ids": ["track-1"]},
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert ok.status_code == 200

    # Alice cannot mutate Bob's playlist (403) or an ownerless playlist (409).
    forbidden = client.post(
        "/api/jellyfin/playlist/pl-bob/add-items",
        json={"item_ids": ["track-1"]},
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert forbidden.status_code == 403

    conflict = client.post(
        "/api/jellyfin/playlist/pl-unknown/add-items",
        json={"item_ids": ["track-1"]},
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert conflict.status_code == 409

    # Alice cannot impersonate Bob via owner_user_id.
    spoof = client.post(
        "/api/jellyfin/playlist/pl-bob/add-items",
        json={"item_ids": ["track-1"], "owner_user_id": "user-2"},
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert spoof.status_code == 403

    # Admin can mutate Bob's playlist.
    admin_ok = client.post(
        "/api/jellyfin/playlist/pl-bob/add-items",
        json={"item_ids": ["track-1"]},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert admin_ok.status_code == 200


# --- Library Import & Health ---

def test_library_import_folder_boundaries(app_env):
    client = app_env["client"]
    admin_token = make_session({"id": "admin-1", "name": "Admin", "is_admin": True})
    headers = {"Authorization": f"Bearer {admin_token}"}

    (app_env["music_dir"] / "VisibleAlbum").mkdir()
    (app_env["music_dir"] / ".hidden-dir").mkdir()

    # Listing roots returns the music root.
    roots = client.get("/api/library/import/folders", headers=headers)
    assert roots.status_code == 200
    assert any(r["path"] == str(app_env["music_dir"]) for r in roots.json()["folders"])

    # Listing inside music root hides dot-directories.
    inside = client.get(
        "/api/library/import/folders",
        params={"path": str(app_env["music_dir"])},
        headers=headers,
    )
    assert inside.status_code == 200
    names = [entry["name"] for entry in inside.json()["folders"]]
    assert "VisibleAlbum" in names
    assert ".hidden-dir" not in names

    # Paths outside allowed roots are rejected.
    outside = client.get(
        "/api/library/import/folders",
        params={"path": "/etc"},
        headers=headers,
    )
    assert outside.status_code == 403
    assert outside.json()["detail"] == "folder_not_allowed"


def test_library_health_scan_and_ignores(app_env):
    client = app_env["client"]
    admin_token = make_session({"id": "admin-1", "name": "Admin", "is_admin": True})
    headers = {"Authorization": f"Bearer {admin_token}"}

    start = client.post("/api/library/health/scan", headers=headers)
    assert start.status_code == 200
    job_id = start.json()["id"]

    # Wait briefly for the background tag-only scan on the empty temp library to finish.
    deadline = time.monotonic() + 5.0
    job = start.json()
    while job["status"] == "scanning" and time.monotonic() < deadline:
        time.sleep(0.05)
        res = client.get(f"/api/library/health/jobs/{job_id}", headers=headers)
        assert res.status_code == 200
        job = res.json()

    assert job["status"] == "ready"
    assert job["issues"] == []

    cleared = client.delete("/api/library/health/ignores", headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["cleared"] == 0


# --- Track Matching ---

def test_title_key_preserves_version_qualifiers():
    assert title_key("Believer") != title_key("Believer (Instrumental)")
    assert title_key("Believer") != title_key("Believer (Live)")
    assert title_key("Song (feat. Guest)") == title_key("Song")
