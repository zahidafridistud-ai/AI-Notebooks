"""Central configuration. Everything can be overridden with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("AI_NOTEBOOK_DATA", ROOT / "data"))
DB_PATH = DATA_DIR / "notebook.db"
INDEX_DIR = DATA_DIR / "indexes"
FILES_DIR = DATA_DIR / "files"

# Model names are configurable because Google renames/retires models over time.
TEXT_MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-2.5-flash")
EMBED_MODEL = os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")
TTS_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
IMAGE_MODEL = os.getenv("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")

MAX_UPLOAD_MB = 25
MAX_CORPUS_CHARS = int(os.getenv("MAX_CORPUS_CHARS", "400000"))
DEMO_MODE = os.getenv("AI_NOTEBOOK_DEMO") == "1"   # offline fake AI, for testing the UI


def ensure_dirs():
    for d in (DATA_DIR, INDEX_DIR, FILES_DIR):
        d.mkdir(parents=True, exist_ok=True)
