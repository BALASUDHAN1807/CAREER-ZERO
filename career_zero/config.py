"""Configuration: paths, .env loading and API settings."""
import os
import sys
from pathlib import Path

WEB = sys.platform == "emscripten"            # running in the browser via pygbag
FROZEN = getattr(sys, "frozen", False)        # running as a PyInstaller app

PACKAGE_DIR = Path(__file__).resolve().parent
# .env lives next to the .exe for desktop builds, at the repo root otherwise.
PROJECT_DIR = Path(sys.executable).resolve().parent if FROZEN else PACKAGE_DIR.parent
DATA_DIR = PACKAGE_DIR / "data"
SEED_FILE = DATA_DIR / "questions.json"


def load_env(path: Path = PROJECT_DIR / ".env") -> None:
    """Minimal .env loader (KEY=VALUE lines). Existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env()


def save_dir() -> Path:
    d = Path(os.getenv("CAREER_ZERO_SAVE_DIR", Path.home() / ".career_zero"))
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return save_dir() / "career_zero.db"


# ---- Question APIs ---------------------------------------------------------
# Browsers block the background thread and cross-site API calls, so the web build stays offline.
ONLINE = os.getenv("CAREER_ZERO_OFFLINE", "0") != "1" and not WEB
OPENTDB_ENABLED = os.getenv("OPENTDB_ENABLED", "1") == "1"
QUIZAPI_KEY = os.getenv("QUIZAPI_KEY", "").strip()
QUIZAPI_URL = os.getenv("QUIZAPI_URL", "https://quizapi.io/api/v1/questions")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")

# When fewer than this many fresh questions remain for a skill, fetch more.
REFILL_THRESHOLD = int(os.getenv("REFILL_THRESHOLD", "15"))

# Shift the game clock forward (days). Handy for testing memory decay without waiting.
TIME_SHIFT_DAYS = float(os.getenv("CAREER_ZERO_TIME_SHIFT_DAYS", "0") or 0)

# ---- Display ---------------------------------------------------------------
WIDTH, HEIGHT = 1280, 720
FPS = 60
SOUND = os.getenv("CAREER_ZERO_SOUND", "1") == "1"
