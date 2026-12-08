"""Persistent per-user application history and server-side sessions."""

import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
import uuid
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import Any, List, Optional

_FEAT_SPLIT = re.compile(r"\s+(?:feat\.?|ft\.?|featuring)\s+|,\s*", re.IGNORECASE)


def _primary_artist(credit: str) -> str:
    head = _FEAT_SPLIT.split(credit.strip(), maxsplit=1)[0].strip()
    return head or credit.strip()


# Columns added after the first release; created on startup when missing.
PLAY_HISTORY_COLUMNS = {
    "listened_seconds": "REAL NOT NULL DEFAULT 0",
    "duration": "REAL NOT NULL DEFAULT 0",
    "cover_url": "TEXT NOT NULL DEFAULT ''",
    "origin": "TEXT NOT NULL DEFAULT 'app'",
    "client": "TEXT NOT NULL DEFAULT ''",
    "jellyfin_marked": "INTEGER NOT NULL DEFAULT 0",
    "updated_at": "REAL NOT NULL DEFAULT 0",
}


class UserDataService:
    SESSION_TTL = 60 * 60 * 24 * 30
    _db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "sonalis.sqlite3")

    @classmethod
    def _connect(cls):
        data_dir = os.path.dirname(cls._db_path)
        # Bind-mounted data directories must be permissioned by the host operator;
        # a non-root container user cannot chmod an existing mountpoint.
        os.makedirs(data_dir, mode=0o700, exist_ok=True)
        db = sqlite3.connect(cls._db_path, timeout=10)
        try:
            os.chmod(cls._db_path, 0o600)
        except PermissionError:
            # The containing private directory still protects the database file.
            pass
        db.row_factory = sqlite3.Row
        return db

    @classmethod
    def initialize(cls):
        with cls._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS app_sessions (
                    token_hash TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    is_guest INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    expires_at REAL NOT NULL,
                    jellyfin_credentials TEXT
                );
                CREATE TABLE IF NOT EXISTS download_history (
                    job_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    user_name TEXT NOT NULL,
                    track_json TEXT NOT NULL,
                    playlist_id TEXT,
                    playlist_name TEXT,
                    status TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS download_history_user_time ON download_history(user_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS play_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    user_name TEXT NOT NULL,
                    track_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    artist TEXT NOT NULL,
                    album TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT 'preview',
                    played_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS play_history_user_time ON play_history(user_id, played_at DESC);
                CREATE TABLE IF NOT EXISTS user_preferences (
                    user_id TEXT NOT NULL,
                    preference TEXT NOT NULL,
                    value TEXT NOT NULL,
                    PRIMARY KEY(user_id, preference)
                );
                CREATE TABLE IF NOT EXISTS health_ignores (
                    issue_id TEXT PRIMARY KEY,
                    path TEXT NOT NULL,
                    code TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    created_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS duplicate_ignores (
                    item_a TEXT NOT NULL,
                    item_b TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    PRIMARY KEY(item_a, item_b)
                );
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(play_history)")}
            for name, ddl in PLAY_HISTORY_COLUMNS.items():
                if name not in columns:
                    db.execute(f"ALTER TABLE play_history ADD COLUMN {name} {ddl}")
            db.execute("CREATE INDEX IF NOT EXISTS play_history_user_track ON play_history(user_id, track_id, played_at)")
            session_columns = {row["name"] for row in db.execute("PRAGMA table_info(app_sessions)")}
            if "jellyfin_credentials" not in session_columns:
                db.execute("ALTER TABLE app_sessions ADD COLUMN jellyfin_credentials TEXT")
            db.execute("UPDATE download_history SET status='interrupted', updated_at=? WHERE status IN ('pending','downloading','tagging','jellyfin_sync')", (time.time(),))

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    # The signed-in user's own Jellyfin token (plus the device ID it was issued for) is kept encrypted with the
    # session, only for calls Jellyfin refuses with the server API key (moving playlist entries). It never
    # reaches the browser and is revoked in Jellyfin when the session ends.
    @classmethod
    def _seal_credentials(cls, credentials: Optional[dict]) -> Optional[str]:
        if not credentials or not credentials.get("token") or not credentials.get("device_id"):
            return None
        from app.services import secret_box
        return secret_box.encrypt(json.dumps({"token": credentials["token"], "device_id": credentials["device_id"]}),
                                  os.path.dirname(cls._db_path))

    @classmethod
    def _open_credentials(cls, sealed: Optional[str]) -> Optional[dict]:
        from app.services import secret_box
        raw = secret_box.decrypt(sealed, os.path.dirname(cls._db_path))
        try:
            data = json.loads(raw) if raw else None
        except ValueError:
            return None
        return data if isinstance(data, dict) and data.get("token") and data.get("device_id") else None

    @classmethod
    def create_session(cls, user: Optional[dict] = None, is_guest: bool = False, jellyfin_credentials: Optional[dict] = None) -> str:
        now = time.time()
        token = secrets.token_urlsafe(36)
        user = user or {}
        user_id = str(user.get("id") or f"guest:{uuid.uuid4()}")
        name = str(user.get("name") or "Guest")
        is_admin = bool(user.get("is_admin", False)) and not is_guest
        sealed = None if is_guest else cls._seal_credentials(jellyfin_credentials)
        with cls._connect() as db:
            db.execute(
                "INSERT INTO app_sessions(token_hash,user_id,display_name,is_admin,is_guest,created_at,expires_at,jellyfin_credentials) VALUES(?,?,?,?,?,?,?,?)",
                (cls._hash_token(token), user_id, name, int(is_admin), int(is_guest), now, now + cls.SESSION_TTL, sealed),
            )
        return token

    @classmethod
    def jellyfin_credentials(cls, token: Optional[str]) -> Optional[dict]:
        """The session's own Jellyfin token and device ID, or None (guest, older session, unreadable key)."""
        if not token:
            return None
        with cls._connect() as db:
            row = db.execute("SELECT jellyfin_credentials FROM app_sessions WHERE token_hash=? AND expires_at>?",
                             (cls._hash_token(token), time.time())).fetchone()
        return cls._open_credentials(row["jellyfin_credentials"]) if row else None

    @classmethod
    def forget_jellyfin_credentials(cls, token: Optional[str]):
        """Drop a stored Jellyfin token that Jellyfin no longer accepts."""
        if token:
            with cls._connect() as db:
                db.execute("UPDATE app_sessions SET jellyfin_credentials=NULL WHERE token_hash=?", (cls._hash_token(token),))

    @classmethod
    def purge_expired_sessions(cls) -> List[dict]:
        """Delete expired sessions; returns their Jellyfin credentials so the caller can revoke them."""
        now = time.time()
        with cls._connect() as db:
            rows = db.execute("SELECT jellyfin_credentials FROM app_sessions WHERE expires_at<=?", (now,)).fetchall()
            db.execute("DELETE FROM app_sessions WHERE expires_at<=?", (now,))
        return [c for c in (cls._open_credentials(row["jellyfin_credentials"]) for row in rows) if c]

    @classmethod
    def get_session(cls, token: Optional[str]) -> Optional[dict]:
        if not token:
            return None
        now = time.time()
        token_hash = cls._hash_token(token)
        with cls._connect() as db:
            row = db.execute("SELECT * FROM app_sessions WHERE token_hash=?", (token_hash,)).fetchone()
            if not row:
                return None
            if row["expires_at"] <= now:
                # Expired rows are removed by purge_expired_sessions, which also revokes their Jellyfin token.
                return None
            return {
                "id": row["user_id"],
                "name": row["display_name"],
                "is_admin": bool(row["is_admin"]),
                "is_guest": bool(row["is_guest"]),
            }

    @classmethod
    def delete_session(cls, token: Optional[str]) -> Optional[dict]:
        """Delete the session; returns its Jellyfin credentials (if any) so the caller can revoke them."""
        if not token:
            return None
        with cls._connect() as db:
            row = db.execute("SELECT jellyfin_credentials FROM app_sessions WHERE token_hash=?", (cls._hash_token(token),)).fetchone()
            db.execute("DELETE FROM app_sessions WHERE token_hash=?", (cls._hash_token(token),))
        return cls._open_credentials(row["jellyfin_credentials"]) if row else None

    @classmethod
    def _user_id(cls, user: dict) -> str:
        return str(user.get("id") or "guest:unknown")

    @classmethod
    def record_download(cls, job_id: str, user: dict, track: dict, playlist_id: Optional[str], playlist_name: Optional[str]):
        now = time.time()
        with cls._connect() as db:
            db.execute("""INSERT INTO download_history
                (job_id,user_id,user_name,track_json,playlist_id,playlist_name,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (job_id, cls._user_id(user), user.get("name", "Guest"), json.dumps(track, ensure_ascii=False), playlist_id, playlist_name, "pending", now, now))

    @classmethod
    def update_download_status(cls, job_id: str, status: str):
        with cls._connect() as db:
            db.execute("UPDATE download_history SET status=?,updated_at=? WHERE job_id=?", (status, time.time(), job_id))

    @classmethod
    def update_download_cover(cls, job_id: str, cover_url: str):
        """Store artwork found during the download so the history row shows it."""
        with cls._connect() as db:
            row = db.execute("SELECT track_json FROM download_history WHERE job_id=?", (job_id,)).fetchone()
            if not row:
                return
            track = json.loads(row["track_json"])
            if track.get("cover_url"):
                return
            track["cover_url"] = cover_url
            db.execute("UPDATE download_history SET track_json=? WHERE job_id=?", (json.dumps(track, ensure_ascii=False), job_id))

    @staticmethod
    def _item_pairs(item_ids: list[str]) -> list[tuple[str, str]]:
        ids = sorted({str(item) for item in item_ids if item})
        return [(a, b) for i, a in enumerate(ids) for b in ids[i + 1:]]

    @classmethod
    def list_duplicate_ignores(cls) -> list[list[str]]:
        """Library tracks a user marked as different songs despite matching titles; shared by every account."""
        with cls._connect() as db:
            return [[row["item_a"], row["item_b"]] for row in db.execute("SELECT item_a,item_b FROM duplicate_ignores")]

    @classmethod
    def add_duplicate_ignores(cls, user: dict, item_ids: list[str]):
        now = time.time()
        with cls._connect() as db:
            db.executemany("INSERT OR IGNORE INTO duplicate_ignores(item_a,item_b,user_id,created_at) VALUES(?,?,?,?)",
                           [(a, b, cls._user_id(user), now) for a, b in cls._item_pairs(item_ids)])

    @classmethod
    def remove_duplicate_ignores(cls, item_ids: list[str]):
        with cls._connect() as db:
            db.executemany("DELETE FROM duplicate_ignores WHERE item_a=? AND item_b=?", cls._item_pairs(item_ids))

    @classmethod
    def list_health_ignores(cls) -> set:
        """Library health issues an administrator marked as fine (keyed by issue code and file path)."""
        with cls._connect() as db:
            return {row["issue_id"] for row in db.execute("SELECT issue_id FROM health_ignores")}

    @classmethod
    def add_health_ignore(cls, user: dict, issue: dict):
        with cls._connect() as db:
            db.execute("INSERT OR IGNORE INTO health_ignores(issue_id,path,code,user_id,created_at) VALUES(?,?,?,?,?)",
                       (issue["id"], issue["path"], issue["code"], cls._user_id(user), time.time()))

    @classmethod
    def clear_health_ignores(cls) -> int:
        with cls._connect() as db:
            return db.execute("DELETE FROM health_ignores").rowcount

    @classmethod
    def list_downloads(cls, user_id: Optional[str] = None, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        with cls._connect() as db:
            if user_id:
                rows = db.execute("SELECT * FROM download_history WHERE user_id=? ORDER BY created_at DESC LIMIT ?", (user_id, limit)).fetchall()
            else:
                rows = db.execute("SELECT * FROM download_history ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) | {"track": json.loads(row["track_json"])} for row in rows]

    @classmethod
    def record_play(
        cls,
        user: dict,
        track: dict,
        source: str = "preview",
        played_at: Optional[float] = None,
        listened: float = 0.0,
    ) -> Optional[int]:
        """Store a playback start and return its row ID (an existing row when the same track started within 30 s).

        Offline clients may supply the original `played_at` epoch and `listened` seconds once back online.
        """
        user_id = cls._user_id(user)
        track_id = str(track.get("id") or "")[:200]
        title = str(track.get("title") or "")[:300]
        artist = str(track.get("artist") or "")[:300]
        if not track_id or not title:
            return None
        cover = str(track.get("cover_url") or "")
        if not cover.startswith(("https://", "/api/")):
            cover = ""
        try:
            duration = max(0.0, min(float(track.get("duration") or 0), 86400.0))
        except (TypeError, ValueError):
            duration = 0.0
        now = time.time()
        ts = now
        if played_at is not None:
            try:
                candidate = float(played_at)
                if now - 86400 * 365 <= candidate <= now + 60:
                    ts = min(candidate, now)
            except (TypeError, ValueError):
                ts = now
        try:
            heard = max(0.0, float(listened or 0))
        except (TypeError, ValueError):
            heard = 0.0
        ceiling = max(0.0, now - ts + 5)
        heard = min(heard, ceiling, duration or ceiling)
        with cls._connect() as db:
            existing = db.execute(
                """SELECT id, listened_seconds FROM play_history
                WHERE user_id=? AND track_id=? AND origin='app' AND played_at BETWEEN ? AND ?
                ORDER BY played_at DESC LIMIT 1""",
                (user_id, track_id, ts - 30, ts + 30),
            ).fetchone()
            if existing:
                if heard > (existing["listened_seconds"] or 0):
                    db.execute(
                        "UPDATE play_history SET listened_seconds=?, updated_at=? WHERE id=?",
                        (heard, now, existing["id"]),
                    )
                return existing["id"]
            cursor = db.execute(
                """INSERT INTO play_history(user_id,user_name,track_id,title,artist,album,source,played_at,listened_seconds,duration,cover_url,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (user_id, user.get("name", "Guest"), track_id, title, artist, str(track.get("album") or "")[:300], source, ts, heard, duration, cover[:1000], now),
            )
            return cursor.lastrowid

    @classmethod
    def update_play_progress(cls, user: dict, play_id: int, listened: float, duration: float) -> Optional[dict]:
        """Raise the listened time of the user's own play; returns the updated row."""
        with cls._connect() as db:
            row = db.execute("SELECT * FROM play_history WHERE id=? AND user_id=? AND origin='app'", (play_id, cls._user_id(user))).fetchone()
            if not row:
                return None
            duration = duration if duration > 0 else row["duration"]
            # Listened time can never exceed the wall-clock time since the play started.
            ceiling = time.time() - row["played_at"] + 5
            listened = max(row["listened_seconds"], min(listened, ceiling, duration or ceiling))
            db.execute("UPDATE play_history SET listened_seconds=?, duration=?, updated_at=? WHERE id=?", (listened, duration, time.time(), play_id))
            return dict(row) | {"listened_seconds": listened, "duration": duration}

    @classmethod
    def claim_jellyfin_mark(cls, play_id: int) -> bool:
        """True once per play: the caller then reports it to Jellyfin."""
        with cls._connect() as db:
            return db.execute("UPDATE play_history SET jellyfin_marked=1 WHERE id=? AND jellyfin_marked=0", (play_id,)).rowcount == 1

    @classmethod
    def find_play_near(cls, user_id: str, track_id: str, start: float, end: float) -> Optional[dict]:
        with cls._connect() as db:
            row = db.execute("""SELECT * FROM play_history WHERE user_id=? AND track_id=? AND played_at BETWEEN ? AND ?
                ORDER BY played_at DESC LIMIT 1""", (user_id, track_id, start, end)).fetchone()
        return dict(row) if row else None

    @classmethod
    def record_external_play(cls, user_id: str, user_name: str, track: dict, played_at: float, listened: float, client: str) -> int:
        """A play made in another Jellyfin client."""
        with cls._connect() as db:
            cursor = db.execute("""INSERT INTO play_history(user_id,user_name,track_id,title,artist,album,source,played_at,
                listened_seconds,duration,origin,client,jellyfin_marked,updated_at) VALUES(?,?,?,?,?,?,'jellyfin',?,?,?,'jellyfin',?,1,?)""",
                (user_id, user_name, track["id"], track["title"][:300], track.get("artist", "")[:300], track.get("album", "")[:300],
                 played_at, listened, track.get("duration", 0), client[:100], time.time()))
            return cursor.lastrowid

    @classmethod
    def set_external_listened(cls, play_id: int, listened: float):
        with cls._connect() as db:
            db.execute("""UPDATE play_history SET listened_seconds=MAX(listened_seconds, MIN(?, CASE WHEN duration>0 THEN duration ELSE ? END)),
                updated_at=? WHERE id=? AND origin='jellyfin'""", (listened, listened, time.time(), play_id))

    @classmethod
    def jellyfin_session_users(cls) -> list[dict]:
        """Jellyfin accounts with a live Sonalis session; their Jellyfin plays are imported."""
        with cls._connect() as db:
            rows = db.execute("""SELECT user_id, MAX(display_name) AS name FROM app_sessions
                WHERE is_guest=0 AND expires_at>? GROUP BY user_id""", (time.time(),)).fetchall()
        return [{"id": row["user_id"], "name": row["name"]} for row in rows]

    @classmethod
    def get_preference(cls, user_id: str, preference: str) -> Optional[str]:
        with cls._connect() as db:
            row = db.execute("SELECT value FROM user_preferences WHERE user_id=? AND preference=?", (user_id, preference)).fetchone()
        return row["value"] if row else None

    @classmethod
    def set_preference(cls, user_id: str, preference: str, value: str):
        with cls._connect() as db:
            db.execute("""INSERT INTO user_preferences(user_id,preference,value) VALUES(?,?,?)
                ON CONFLICT(user_id,preference) DO UPDATE SET value=excluded.value""", (user_id, preference, value))

    @classmethod
    def list_plays(cls, user_id: Optional[str] = None, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 500))
        with cls._connect() as db:
            if user_id:
                rows = db.execute("SELECT * FROM play_history WHERE user_id=? ORDER BY played_at DESC LIMIT ?", (user_id, limit)).fetchall()
            else:
                rows = db.execute("SELECT * FROM play_history ORDER BY played_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(row) for row in rows]

    @classmethod
    def listening_stats(
        cls,
        user_id: str,
        period: str = "month",
        year: Optional[int] = None,
        tz_offset_min: int = 0,
    ) -> dict:
        """Aggregate listening analytics (always-on Replay + year-end Wrapped) for one user."""
        if period not in {"week", "month", "year", "all"}:
            period = "month"
        tz_offset_min = max(-840, min(840, int(tz_offset_min or 0)))
        tz = timezone(timedelta(minutes=-tz_offset_min))
        now_dt = datetime.now(tz)
        today = now_dt.date()
        current_year = today.year
        target_year = year if (isinstance(year, int) and 2000 <= year <= current_year + 1) else current_year

        if period == "week":
            start_dt = datetime(today.year, today.month, today.day, tzinfo=tz) - timedelta(days=6)
            end_dt = now_dt
            prev_start_dt = start_dt - timedelta(days=7)
            prev_end_dt = start_dt
        elif period == "month":
            start_dt = datetime(today.year, today.month, today.day, tzinfo=tz) - timedelta(days=29)
            end_dt = now_dt
            prev_start_dt = start_dt - timedelta(days=30)
            prev_end_dt = start_dt
        elif period == "year":
            start_dt = datetime(target_year, 1, 1, tzinfo=tz)
            next_year_dt = datetime(target_year + 1, 1, 1, tzinfo=tz)
            end_dt = min(now_dt, next_year_dt) if target_year == current_year else next_year_dt
            prev_start_dt = datetime(target_year - 1, 1, 1, tzinfo=tz)
            prev_end_dt = prev_start_dt + (end_dt - start_dt)
        else:
            start_dt = datetime(2000, 1, 1, tzinfo=tz)
            end_dt = now_dt
            prev_start_dt = None
            prev_end_dt = None

        start_ts = start_dt.timestamp()
        end_ts = end_dt.timestamp()
        prev_start_ts = prev_start_dt.timestamp() if prev_start_dt else None
        prev_end_ts = prev_end_dt.timestamp() if prev_end_dt else None

        with cls._connect() as db:
            rows = db.execute(
                """SELECT track_id, title, artist, album, source, origin, played_at, listened_seconds, duration, cover_url
                FROM play_history
                WHERE user_id=? AND source != 'preview'
                ORDER BY played_at ASC""",
                (user_id,),
            ).fetchall()

        available_years_set: set[int] = set()
        prev_seconds = 0.0

        def effective_seconds(row) -> float:
            raw = float(row["listened_seconds"] or 0)
            dur = float(row["duration"] or 0)
            if raw > 0:
                return min(raw, dur) if dur > 0 else raw
            if row["origin"] == "jellyfin" and dur > 0:
                return dur
            return 0.0

        total_seconds = 0.0
        total_plays = 0
        skipped_plays = 0
        completed_plays = 0
        measurable_plays = 0
        offline_plays = 0
        stream_plays = 0

        track_map: dict[str, dict[str, Any]] = {}
        track_day_counts: dict[tuple[str, str], int] = defaultdict(int)
        artist_map: dict[str, dict[str, Any]] = {}
        album_map: dict[tuple[str, str], dict[str, Any]] = {}
        day_minutes: dict[str, float] = defaultdict(float)
        day_plays: dict[str, int] = defaultdict(int)
        month_minutes: dict[tuple[int, int], float] = defaultdict(float)
        month_plays: dict[tuple[int, int], int] = defaultdict(int)
        year_minutes: dict[int, float] = defaultdict(float)
        year_plays: dict[int, int] = defaultdict(int)
        weekday_seconds = [0.0] * 7
        weekday_plays = [0] * 7
        tod_seconds = {"morning": 0.0, "afternoon": 0.0, "evening": 0.0, "night": 0.0}
        active_dates: set[date] = set()
        all_active_dates: set[date] = set()

        for row in rows:
            ts = float(row["played_at"] or 0)
            if ts <= 0:
                continue
            dt = datetime.fromtimestamp(ts, tz)
            available_years_set.add(dt.year)
            sec = effective_seconds(row)
            dur = float(row["duration"] or 0)
            raw = float(row["listened_seconds"] or 0)
            is_short_skip = 0 < raw < 15 and (dur == 0 or raw < dur * 0.25)

            if not is_short_skip:
                all_active_dates.add(dt.date())

            if prev_start_ts is not None and prev_end_ts is not None and prev_start_ts <= ts < prev_end_ts:
                prev_seconds += sec

            if not (start_ts <= ts <= end_ts):
                continue

            total_seconds += sec
            if is_short_skip:
                skipped_plays += 1
                if dur > 0:
                    measurable_plays += 1
                continue

            total_plays += 1
            if row["source"] == "downloaded":
                offline_plays += 1
            else:
                stream_plays += 1

            if dur > 0 and (raw > 0 or row["origin"] == "jellyfin"):
                measurable_plays += 1
                if sec >= dur * 0.75:
                    completed_plays += 1

            day_key = dt.strftime("%Y-%m-%d")
            active_dates.add(dt.date())
            day_minutes[day_key] += sec / 60.0
            day_plays[day_key] += 1
            month_minutes[(dt.year, dt.month)] += sec / 60.0
            month_plays[(dt.year, dt.month)] += 1
            year_minutes[dt.year] += sec / 60.0
            year_plays[dt.year] += 1

            wd = dt.weekday()
            weekday_seconds[wd] += sec
            weekday_plays[wd] += 1

            hour = dt.hour
            if 6 <= hour < 12:
                tod_seconds["morning"] += sec
            elif 12 <= hour < 18:
                tod_seconds["afternoon"] += sec
            elif 18 <= hour < 24:
                tod_seconds["evening"] += sec
            else:
                tod_seconds["night"] += sec

            tid = row["track_id"]
            cover = row["cover_url"] or f"/api/jellyfin/image/{tid}"
            title = row["title"] or ""
            artist = row["artist"] or ""
            album = row["album"] or ""

            t_entry = track_map.get(tid)
            if not t_entry:
                t_entry = {
                    "id": tid,
                    "title": title,
                    "artist": artist,
                    "album": album,
                    "cover_url": cover,
                    "duration": dur,
                    "plays": 0,
                    "seconds": 0.0,
                }
                track_map[tid] = t_entry
            t_entry["plays"] += 1
            t_entry["seconds"] += sec
            if dur > 0 and not t_entry["duration"]:
                t_entry["duration"] = dur
            track_day_counts[(tid, day_key)] += 1

            if artist:
                primary = _primary_artist(artist)
                a_key = primary.lower()
                a_entry = artist_map.get(a_key)
                if not a_entry:
                    a_entry = {
                        "artist": primary,
                        "plays": 0,
                        "seconds": 0.0,
                        "tracks": set(),
                        "cover_url": cover,
                        "top_track_plays": 0,
                    }
                    artist_map[a_key] = a_entry
                a_entry["plays"] += 1
                a_entry["seconds"] += sec
                a_entry["tracks"].add(tid)
                if t_entry["plays"] > a_entry["top_track_plays"]:
                    a_entry["top_track_plays"] = t_entry["plays"]
                    a_entry["cover_url"] = cover

            if album:
                alb_artist = _primary_artist(artist) if artist else ""
                alb_key = (album.lower(), alb_artist.lower())
                alb_entry = album_map.get(alb_key)
                if not alb_entry:
                    alb_entry = {
                        "album": album,
                        "artist": alb_artist,
                        "plays": 0,
                        "seconds": 0.0,
                        "cover_url": cover,
                    }
                    album_map[alb_key] = alb_entry
                alb_entry["plays"] += 1
                alb_entry["seconds"] += sec

        # Compute streaks.
        def longest_streak(dates: set) -> int:
            if not dates:
                return 0
            ordered = sorted(dates)
            best = cur = 1
            for i in range(1, len(ordered)):
                if (ordered[i] - ordered[i - 1]).days == 1:
                    cur += 1
                    if cur > best:
                        best = cur
                else:
                    cur = 1
            return best

        cur_streak = 0
        cursor_day = today
        if cursor_day not in all_active_dates:
            cursor_day = today - timedelta(days=1)
        while cursor_day in all_active_dates:
            cur_streak += 1
            cursor_day -= timedelta(days=1)

        # Peak day per track & overall binge track (most plays of one song on a single day).
        track_peak_day: dict[str, tuple[str, int]] = {}
        binge: Optional[dict[str, Any]] = None
        for (tid, day_key), count in track_day_counts.items():
            prev_peak = track_peak_day.get(tid)
            if not prev_peak or count > prev_peak[1] or (count == prev_peak[1] and day_key > prev_peak[0]):
                track_peak_day[tid] = (day_key, count)
            if count >= 2 and (not binge or count > binge["plays"]):
                tr = track_map[tid]
                binge = {
                    "id": tid,
                    "title": tr["title"],
                    "artist": tr["artist"],
                    "cover_url": tr["cover_url"],
                    "date": day_key,
                    "plays": count,
                }

        top_tracks_sorted = sorted(track_map.values(), key=lambda x: (-x["plays"], -x["seconds"]))[:20]
        top_tracks = [
            {
                "id": tr["id"],
                "title": tr["title"],
                "artist": tr["artist"],
                "album": tr["album"],
                "cover_url": tr["cover_url"],
                "duration": round(tr["duration"]),
                "plays": tr["plays"],
                "minutes": round(tr["seconds"] / 60.0, 1),
                "peak_day": track_peak_day[tr["id"]][0] if tr["id"] in track_peak_day else None,
                "peak_day_plays": track_peak_day[tr["id"]][1] if tr["id"] in track_peak_day else 0,
            }
            for tr in top_tracks_sorted
        ]

        top_artists_sorted = sorted(artist_map.values(), key=lambda x: (-x["seconds"], -x["plays"]))[:10]
        top_artists = [
            {
                "artist": a["artist"],
                "plays": a["plays"],
                "minutes": round(a["seconds"] / 60.0, 1),
                "tracks": len(a["tracks"]),
                "cover_url": a["cover_url"],
                "share_pct": round((a["seconds"] / total_seconds) * 100) if total_seconds > 0 else 0,
            }
            for a in top_artists_sorted
        ]

        top_albums_sorted = sorted(album_map.values(), key=lambda x: (-x["seconds"], -x["plays"]))[:10]
        top_albums = [
            {
                "album": alb["album"],
                "artist": alb["artist"],
                "plays": alb["plays"],
                "minutes": round(alb["seconds"] / 60.0, 1),
                "cover_url": alb["cover_url"],
            }
            for alb in top_albums_sorted
        ]

        # Build timeline buckets.
        timeline: list[dict[str, Any]] = []
        if period == "week":
            for i in range(7):
                d = (start_dt + timedelta(days=i)).date()
                k = d.strftime("%Y-%m-%d")
                timeline.append({"key": k, "kind": "day", "weekday": d.weekday(), "day": d.day, "month": d.month, "minutes": round(day_minutes[k], 1), "plays": day_plays[k]})
        elif period == "month":
            for i in range(30):
                d = (start_dt + timedelta(days=i)).date()
                k = d.strftime("%Y-%m-%d")
                timeline.append({"key": k, "kind": "day", "weekday": d.weekday(), "day": d.day, "month": d.month, "minutes": round(day_minutes[k], 1), "plays": day_plays[k]})
        elif period == "year":
            for m in range(1, 13):
                timeline.append({"key": f"{target_year}-{m:02d}", "kind": "month", "year": target_year, "month": m, "minutes": round(month_minutes[(target_year, m)], 1), "plays": month_plays[(target_year, m)]})
        else:
            if len(available_years_set) > 2:
                for y in sorted(available_years_set):
                    timeline.append({"key": str(y), "kind": "year", "year": y, "minutes": round(year_minutes[y], 1), "plays": year_plays[y]})
            else:
                months_ordered = sorted(month_minutes.keys())[-12:]
                for y, m in months_ordered:
                    timeline.append({"key": f"{y}-{m:02d}", "kind": "month", "year": y, "month": m, "minutes": round(month_minutes[(y, m)], 1), "plays": month_plays[(y, m)]})

        tod_total = sum(tod_seconds.values())
        time_of_day = {
            k: {
                "minutes": round(v / 60.0, 1),
                "pct": round((v / tod_total) * 100) if tod_total > 0 else 0,
            }
            for k, v in tod_seconds.items()
        }
        dominant_period = max(tod_seconds, key=lambda k: tod_seconds[k]) if tod_total > 0 else "evening"

        weekdays = [
            {"day": d, "minutes": round(weekday_seconds[d] / 60.0, 1), "plays": weekday_plays[d]}
            for d in range(7)
        ]
        top_weekday = max(range(7), key=lambda d: (weekday_seconds[d], weekday_plays[d])) if total_plays > 0 else 0

        peak_month = None
        if month_minutes:
            (pm_y, pm_m), pm_min = max(month_minutes.items(), key=lambda kv: (kv[1], month_plays[kv[0]]))
            peak_month = {"year": pm_y, "month": pm_m, "minutes": round(pm_min, 1), "plays": month_plays[(pm_y, pm_m)]}

        peak_day = None
        if day_minutes:
            pd_k, pd_min = max(day_minutes.items(), key=lambda kv: (kv[1], day_plays[kv[0]]))
            peak_day = {"date": pd_k, "minutes": round(pd_min, 1), "plays": day_plays[pd_k]}

        available_years = sorted(available_years_set | {current_year}, reverse=True)
        completion_rate = round((completed_plays / measurable_plays) * 100) if measurable_plays > 0 else 100

        return {
            "period": period,
            "year": target_year if period == "year" else None,
            "available_years": available_years,
            "summary": {
                "total_seconds": round(total_seconds),
                "total_minutes": round(total_seconds / 60.0),
                "previous_minutes": round(prev_seconds / 60.0) if prev_start_ts is not None else None,
                "total_plays": total_plays,
                "skipped_plays": skipped_plays,
                "unique_tracks": len(track_map),
                "unique_artists": len(artist_map),
                "unique_albums": len(album_map),
                "longest_streak_days": longest_streak(active_dates),
                "current_streak_days": cur_streak,
                "active_days": len(active_dates),
                "completion_rate": completion_rate,
                "offline_plays": offline_plays,
                "stream_plays": stream_plays,
            },
            "top_tracks": top_tracks,
            "top_artists": top_artists,
            "top_albums": top_albums,
            "timeline": timeline,
            "habits": {
                "time_of_day": time_of_day,
                "dominant_period": dominant_period,
                "weekdays": weekdays,
                "top_weekday": top_weekday,
                "peak_month": peak_month,
                "peak_day": peak_day,
                "binge_track": binge,
            },
        }

    @classmethod
    def get_show_other_users_controls(cls, user: dict) -> bool:
        if not user.get("is_admin"):
            return False
        with cls._connect() as db:
            row = db.execute("SELECT value FROM user_preferences WHERE user_id=? AND preference='show_other_users_controls'", (cls._user_id(user),)).fetchone()
        return row["value"] == "true" if row else True

    @classmethod
    def set_show_other_users_controls(cls, user: dict, value: bool):
        with cls._connect() as db:
            db.execute("""INSERT INTO user_preferences(user_id,preference,value) VALUES(?, 'show_other_users_controls', ?)
                ON CONFLICT(user_id,preference) DO UPDATE SET value=excluded.value""",
                (cls._user_id(user), "true" if value else "false"))


UserDataService.initialize()
