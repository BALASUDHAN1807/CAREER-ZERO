"""Keep the save database across page reloads in the web build.

pygbag's file system is wiped on reload, so the SQLite file is copied into the browser's
localStorage (base64) and restored on the next visit. Does nothing on desktop.
"""
import base64
from pathlib import Path

from . import config

KEY = "career_zero_save_v1"


def _storage():
    if not config.WEB:
        return None
    try:
        import platform                      # pygbag's platform module exposes the JS window
        return platform.window.localStorage
    except Exception:
        return None


def restore(db_file: Path) -> bool:
    store = _storage()
    if store is None:
        return False
    try:
        data = store.getItem(KEY)
        if data:
            db_file.write_bytes(base64.b64decode(str(data)))
            return True
    except Exception as e:
        print("CAREER//ZERO: could not restore save:", e)
    return False


def persist(db_file: Path) -> bool:
    store = _storage()
    if store is None or not db_file.exists():
        return False
    try:
        store.setItem(KEY, base64.b64encode(db_file.read_bytes()).decode("ascii"))
        return True
    except Exception as e:                   # e.g. storage full or disabled: keep playing
        print("CAREER//ZERO: could not persist save:", e)
        return False
