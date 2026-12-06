"""Controlled temporary storage, in-memory analysis store, and optional Supabase hook."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Iterator

from app.schemas.analysis import AnalysisResultResponse
from app.schemas.chat import HistoryEntry

_DB_PATH = Path(__file__).resolve().parents[2] / "local_analyses.sqlite3"


def _init_sqlite() -> None:
    with sqlite3.connect(_DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS analyses_store (
                analysis_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                document_type TEXT NOT NULL,
                language TEXT NOT NULL,
                page_count INTEGER NOT NULL,
                summary TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


_init_sqlite()


@contextmanager
def controlled_temp_workspace(prefix: str = "aimed_") -> Iterator[Path]:
    """Create an isolated temporary directory that is always wiped on exit."""
    with TemporaryDirectory(prefix=prefix) as tmp_dir:
        yield Path(tmp_dir)


def save_analysis_record(
    user_id: str,
    filename: str,
    result: AnalysisResultResponse,
) -> None:
    """Persist validated structured analysis per user_id (never raw patient file bytes)."""
    now_iso = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(_DB_PATH) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO analyses_store (
                analysis_id, user_id, filename, document_type,
                language, page_count, summary, payload_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                result.analysis_id,
                user_id,
                filename,
                result.document_type,
                result.language,
                result.page_count,
                result.summary,
                result.model_dump_json(),
                now_iso,
            ),
        )
        conn.commit()


def get_analysis_record(analysis_id: str, user_id: str) -> AnalysisResultResponse | None:
    """Fetch a stored analysis strictly checking user ownership."""
    with sqlite3.connect(_DB_PATH) as conn:
        row = conn.execute(
            "SELECT payload_json FROM analyses_store WHERE analysis_id = ? AND user_id = ?",
            (analysis_id, user_id),
        ).fetchone()
    if not row:
        return None
    return AnalysisResultResponse.model_validate_json(row[0])


def list_user_history(user_id: str, limit: int = 25) -> list[HistoryEntry]:
    """List analysis history belonging exclusively to user_id."""
    with sqlite3.connect(_DB_PATH) as conn:
        rows = conn.execute(
            """
            SELECT analysis_id, filename, document_type, language,
                   page_count, created_at, summary
            FROM analyses_store
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()

    return [
        HistoryEntry(
            analysis_id=r[0],
            filename=r[1],
            document_type=r[2],
            language=r[3],
            page_count=r[4],
            created_at=r[5],
            summary=r[6],
        )
        for r in rows
    ]


def delete_analysis_record(analysis_id: str, user_id: str) -> bool:
    """Delete an analysis belonging to user_id; returns True if deleted."""
    with sqlite3.connect(_DB_PATH) as conn:
        cursor = conn.execute(
            "DELETE FROM analyses_store WHERE analysis_id = ? AND user_id = ?",
            (analysis_id, user_id),
        )
        conn.commit()
        return cursor.rowcount > 0
