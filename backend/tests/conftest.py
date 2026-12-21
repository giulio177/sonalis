import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import main  # noqa: E402
from app.config import settings  # noqa: E402
from app.services.cbr_service import CbrConverter  # noqa: E402
from app.services.jellyfin_connection import JellyfinConnection  # noqa: E402
from app.services.jellyfin_service import JellyfinService  # noqa: E402
from app.services.library_health import LibraryHealth  # noqa: E402
from app.services.library_import import LibraryImporter  # noqa: E402
from app.services.play_sync_service import PlaySync  # noqa: E402
from app.services.user_data_service import UserDataService  # noqa: E402


@pytest.fixture()
def app_env(tmp_path, monkeypatch):
    music_dir = tmp_path / "music"
    data_dir = tmp_path / "data"
    music_dir.mkdir()
    data_dir.mkdir()

    monkeypatch.setenv("MUSIC_OUTPUT_DIR", str(music_dir))
    monkeypatch.setenv("SONALIS_CONFIG", str(data_dir / "config.json"))
    monkeypatch.setenv("SONALIS_SECRET", "test-secret-for-unit-tests")
    monkeypatch.setenv("MUSIC_IMPORT_DIR", str(tmp_path / "import"))

    monkeypatch.setattr(UserDataService, "_db_path", str(data_dir / "sonalis.sqlite3"))
    UserDataService.initialize()

    monkeypatch.setattr(settings, "MUSIC_OUTPUT_DIR", str(music_dir))
    monkeypatch.setattr(settings, "SETUP_COMPLETED", True)
    monkeypatch.setattr(settings, "JELLYFIN_URL", "http://jellyfin.test:8096")
    monkeypatch.setattr(settings, "JELLYFIN_API_KEY", "test-api-key")
    monkeypatch.setattr(settings, "JELLYFIN_USER_ID", None)
    monkeypatch.setattr(settings, "LANGUAGE", "en")
    monkeypatch.setattr(settings, "LYRICS_EDIT_USERS", False)
    monkeypatch.setattr(settings, "CBR_CONVERT", False)

    main.ADMIN_ROLE_CHECK_CACHE.clear()
    LibraryHealth.jobs.clear()
    LibraryImporter.jobs.clear()

    users = [
        {"id": "admin-1", "name": "Admin", "is_admin": True},
        {"id": "user-1", "name": "Alice", "is_admin": False},
        {"id": "user-2", "name": "Bob", "is_admin": False},
    ]

    async def fake_get_users():
        return list(users)

    async def fake_music_paths(*args, **kwargs):
        return [str(music_dir)]

    async def noop_async(*args, **kwargs):
        return None

    monkeypatch.setattr(JellyfinService, "get_users", staticmethod(fake_get_users))
    monkeypatch.setattr(JellyfinService, "get_music_library_paths", staticmethod(fake_music_paths))
    monkeypatch.setattr(PlaySync, "start", classmethod(lambda cls: None))
    monkeypatch.setattr(CbrConverter, "start", classmethod(lambda cls: None))
    monkeypatch.setattr(JellyfinConnection, "repair", classmethod(lambda cls: noop_async()))
    monkeypatch.setattr(main, "purge_expired_sessions_loop", noop_async)

    with TestClient(main.app) as client:
        yield {
            "client": client,
            "music_dir": music_dir,
            "data_dir": data_dir,
            "users": users,
        }


def make_session(user: dict) -> str:
    return UserDataService.create_session(user)
