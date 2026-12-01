"""Converts variable bitrate MP3 files in the library to 320 kbps constant bitrate, in the background.

A variable bitrate MP3 has no exact time-to-byte map, so a player streaming it estimates where a seek lands
(iOS lands seconds away, which shifts synced lyrics); a constant bitrate one seeks exactly. New downloads are
already constant bitrate. When `cbr_convert` is on, a pass runs at startup and every 6 hours: one file at a
time at the lowest CPU priority, skipping files changed in the last 10 minutes and pausing while a library
import runs. Each file keeps its path, tags, cover, and lyrics sidecar (so the Jellyfin item stays); the old
audio is kept in `data/replaced-files/` for 30 days and logged like Change File. Files that fail are listed
in `data/cbr-conversion.json` and tried again only after they change.
"""
import asyncio
import json
import os
import time
from typing import Optional

from mutagen.mp3 import MP3, BitrateMode

from app.config import settings
from app.services import file_replace_service
from app.services.jellyfin_service import JellyfinService
from app.services.library_import import LibraryImporter

STATE_FILE = os.path.join(file_replace_service.DATA_DIR, "cbr-conversion.json")
PASS_INTERVAL = 6 * 3600
SETTLE_SECONDS = 600
BITRATE = "320k"


def needs_conversion(path: str) -> bool:
    """True for an MP3 with a variable (or average) bitrate header; files without one are left alone."""
    try:
        return MP3(path).info.bitrate_mode in (BitrateMode.VBR, BitrateMode.ABR)
    except Exception:
        return False


class CbrConverter:
    status = {"running": False, "pending": 0, "converted": 0, "failed": 0, "current": None, "last_pass": None}
    _task: Optional[asyncio.Task] = None
    _wake: Optional[asyncio.Event] = None

    @classmethod
    def start(cls):
        if cls._task is None:
            cls._wake = asyncio.Event()
            cls._task = asyncio.create_task(cls._loop())

    @classmethod
    def poke(cls):
        """Run a pass now (the setting was just turned on)."""
        if cls._wake is not None:
            cls._wake.set()

    @classmethod
    def snapshot(cls) -> dict:
        return {**cls.status, "enabled": bool(settings.CBR_CONVERT)}

    @classmethod
    async def _loop(cls):
        await asyncio.sleep(60)  # let startup (Jellyfin repair, scans) finish first
        while True:
            if settings.CBR_CONVERT:
                try:
                    await cls._pass()
                except Exception as exc:
                    print(f"[CBR] pass failed: {exc}")
                finally:
                    cls.status.update(running=False, current=None)
            try:
                await asyncio.wait_for(cls._wake.wait(), timeout=PASS_INTERVAL)
            except asyncio.TimeoutError:
                pass
            cls._wake.clear()

    @staticmethod
    def _load_failures() -> dict:
        try:
            with open(STATE_FILE, encoding="utf-8") as handle:
                data = json.load(handle)
            return data.get("failed", {}) if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    @staticmethod
    def _save_failures(failed: dict):
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump({"failed": failed}, handle, ensure_ascii=False, indent=1)
        os.replace(tmp, STATE_FILE)

    @staticmethod
    def _signature(path: str) -> list:
        stat = os.stat(path)
        return [int(stat.st_mtime), stat.st_size]

    @classmethod
    def _candidates(cls, failed: dict) -> list:
        root = os.path.realpath(settings.MUSIC_OUTPUT_DIR)
        found = []
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for name in files:
                if not name.lower().endswith(".mp3") or name.startswith("."):
                    continue
                path = os.path.join(folder, name)
                try:
                    signature = cls._signature(path)
                except OSError:
                    continue
                if failed.get(path, {}).get("signature") == signature:
                    continue
                if time.time() - signature[0] < SETTLE_SECONDS:
                    continue
                if needs_conversion(path):
                    found.append(path)
        return sorted(found)

    @classmethod
    async def _pass(cls):
        failed = await asyncio.to_thread(cls._load_failures)
        # Forget failures of files that are gone.
        failed = {path: entry for path, entry in failed.items() if os.path.isfile(path)}
        paths = await asyncio.to_thread(cls._candidates, failed)
        cls.status.update(running=True, pending=len(paths), failed=len(failed))
        for index, path in enumerate(paths):
            if not settings.CBR_CONVERT:
                break
            while LibraryImporter._busy.locked():
                await asyncio.sleep(30)
            cls.status.update(current=os.path.relpath(path, settings.MUSIC_OUTPUT_DIR), pending=len(paths) - index)
            try:
                await cls.convert(path)
                cls.status["converted"] += 1
                failed.pop(path, None)
            except Exception as exc:
                print(f"[CBR] {path}: {exc}")
                try:
                    failed[path] = {"signature": cls._signature(path), "error": str(exc)[:300], "at": time.time()}
                except OSError:
                    failed.pop(path, None)
            cls.status["failed"] = len(failed)
            await asyncio.to_thread(cls._save_failures, failed)
        cls.status.update(pending=0, last_pass=time.time())

    @classmethod
    async def convert(cls, path: str):
        """Re-encode one file at 320 kbps CBR and put it in place of the original (same path, tags, cover)."""
        before = cls._signature(path)
        length = file_replace_service.audio_length(path)
        tmp_dir = os.path.join(file_replace_service.DATA_DIR, "replace-tmp")
        os.makedirs(tmp_dir, exist_ok=True)
        tmp = os.path.join(tmp_dir, f"cbr-{os.getpid()}-{time.time_ns()}.mp3")
        try:
            proc = await asyncio.create_subprocess_exec(
                "nice", "-n", "19", "ffmpeg", "-v", "error", "-y", "-threads", "1", "-i", path,
                "-map", "0:a:0", "-map_metadata", "-1", "-c:a", "libmp3lame", "-b:a", BITRATE, "-write_xing", "1",
                tmp, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=900)
            if proc.returncode != 0 or not os.path.isfile(tmp) or os.path.getsize(tmp) < 1024:
                raise RuntimeError(stderr.decode(errors="replace")[:300] or "ffmpeg failed")
            new_length = file_replace_service.audio_length(tmp)
            if not new_length or abs(new_length - length) > 1.0:
                raise RuntimeError(f"length changed from {length:.2f} s to {new_length:.2f} s")
            if needs_conversion(tmp):
                raise RuntimeError("the new file is not constant bitrate")
            # Tags, cover, and embedded lyrics come over as they are.
            await asyncio.to_thread(file_replace_service.copy_tags, path, tmp)
            if cls._signature(path) != before:
                raise RuntimeError("the file changed during the conversion")
            await asyncio.to_thread(file_replace_service.backup_and_log, path, "", "", "cbr-conversion",
                                    {"cbr": BITRATE})
            await asyncio.to_thread(file_replace_service.install_file, tmp, path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        # Jellyfin reads the new audio (same item, since the path is unchanged).
        try:
            await JellyfinService.scan_file(path, wait=0, changed=True)
        except Exception as exc:
            print(f"[CBR] Jellyfin refresh of {path}: {exc}")
