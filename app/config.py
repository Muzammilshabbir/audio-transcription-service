import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
CHUNK_DIR = DATA_DIR / "chunks"

DATABASE_PATH = Path(os.getenv("DATABASE_PATH", DATA_DIR / "jobs.db"))

MODEL_NAME = os.getenv("WHISPER_MODEL", "base")
MAX_FILE_SIZE_MB = int(os.getenv("MAX_FILE_SIZE_MB", "500"))
MAX_WORKERS = int(os.getenv("MAX_WORKERS", "2"))
MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))
CHUNK_SECONDS = int(os.getenv("CHUNK_SECONDS", "600"))

ALLOWED_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".webm"}

for directory in (DATA_DIR, UPLOAD_DIR, CHUNK_DIR):
    directory.mkdir(parents=True, exist_ok=True)
