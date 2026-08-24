import sqlite3
import threading
from datetime import datetime, timezone
from typing import Optional

from .config import DATABASE_PATH

_lock = threading.Lock()


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_connection():
    connection = sqlite3.connect(DATABASE_PATH, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with _lock:
        conn = get_connection()
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                language TEXT,
                transcript TEXT,
                segments_json TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.commit()
        conn.close()


def create_job(job_id: str, filename: str, file_path: str):
    now = utc_now()
    with _lock:
        conn = get_connection()
        conn.execute(
            """
            INSERT INTO jobs
            (id, filename, file_path, status, attempts, created_at, updated_at)
            VALUES (?, ?, ?, 'queued', 0, ?, ?)
            """,
            (job_id, filename, file_path, now, now),
        )
        conn.commit()
        conn.close()


def update_job(job_id: str, **fields):
    if not fields:
        return

    fields["updated_at"] = utc_now()
    assignments = ", ".join(f"{key} = ?" for key in fields)
    values = list(fields.values()) + [job_id]

    with _lock:
        conn = get_connection()
        conn.execute(
            f"UPDATE jobs SET {assignments} WHERE id = ?",
            values,
        )
        conn.commit()
        conn.close()


def get_job(job_id: str) -> Optional[dict]:
    with _lock:
        conn = get_connection()
        row = conn.execute(
            "SELECT * FROM jobs WHERE id = ?", (job_id,)
        ).fetchone()
        conn.close()

    return dict(row) if row else None
