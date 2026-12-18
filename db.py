import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


def _db_path() -> str:
    return os.environ.get("SQLITE_DB_PATH", "songwriter.db")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db() -> None:
    with closing(_connect()) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                brief_text TEXT,
                forbidden_json TEXT,
                category_none_json TEXT,
                created_at TEXT
            );

            CREATE TABLE IF NOT EXISTS variants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                slot INTEGER,
                text TEXT,
                version INTEGER,
                created_at TEXT,
                FOREIGN KEY(session_id) REFERENCES sessions(id)
            );

            CREATE TABLE IF NOT EXISTS edits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER,
                target TEXT,
                request_text TEXT,
                mode TEXT,
                created_at TEXT,
                FOREIGN KEY(session_id) REFERENCES sessions(id)
            );
            """
        )
        conn.commit()


def create_session(
    brief_text: str,
    forbidden: list | None = None,
    category_none: list | None = None,
) -> int:
    now = _now()
    with closing(_connect()) as conn:
        with conn:
            cursor = conn.execute(
                "INSERT INTO sessions "
                "(brief_text, forbidden_json, category_none_json, created_at) "
                "VALUES (?, ?, ?, ?)",
                (
                    brief_text,
                    json.dumps(forbidden or [], ensure_ascii=False),
                    json.dumps(category_none or [], ensure_ascii=False),
                    now,
                ),
            )
            return cursor.lastrowid


def save_variant(session_id: int, slot: int, text: str) -> int:
    now = _now()
    with closing(_connect()) as conn:
        with conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 "
                "FROM variants WHERE session_id = ? AND slot = ?",
                (session_id, slot),
            ).fetchone()
            version = row[0]
            cursor = conn.execute(
                "INSERT INTO variants "
                "(session_id, slot, text, version, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (session_id, slot, text, version, now),
            )
            return cursor.lastrowid


def get_current_variants(session_id: int) -> dict[int, str]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT slot, text FROM variants "
            "WHERE id IN ("
            "    SELECT MAX(id) FROM variants "
            "    WHERE session_id = ? GROUP BY slot"
            ") ORDER BY slot",
            (session_id,),
        ).fetchall()
    return {row["slot"]: row["text"] for row in rows}


def get_history(session_id: int, slot: int | None = None) -> list[dict]:
    query = (
        "SELECT id, slot, version, text, created_at "
        "FROM variants WHERE session_id = ?"
    )
    params: list = [session_id]
    if slot is not None:
        query += " AND slot = ?"
        params.append(slot)
    query += " ORDER BY created_at ASC, version ASC, id ASC"

    with closing(_connect()) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def rollback_last(session_id: int, slot: int) -> str | None:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT text FROM variants "
            "WHERE session_id = ? AND slot = ? "
            "ORDER BY version DESC, id DESC LIMIT 2",
            (session_id, slot),
        ).fetchall()
    if len(rows) < 2:
        return None
    return rows[1]["text"]


def save_edit(
    session_id: int, target: str, request_text: str, mode: str
) -> int:
    now = _now()
    with closing(_connect()) as conn:
        with conn:
            cursor = conn.execute(
                "INSERT INTO edits "
                "(session_id, target, request_text, mode, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (session_id, target, request_text, mode, now),
            )
            return cursor.lastrowid


def update_session(
    session_id: int,
    forbidden: list | None = None,
    category_none: list | None = None,
) -> None:
    updates = []
    params: list = []
    if forbidden is not None:
        updates.append("forbidden_json = ?")
        params.append(json.dumps(forbidden, ensure_ascii=False))
    if category_none is not None:
        updates.append("category_none_json = ?")
        params.append(json.dumps(category_none, ensure_ascii=False))
    if not updates:
        return

    params.append(session_id)
    with closing(_connect()) as conn:
        with conn:
            conn.execute(
                f"UPDATE sessions SET {', '.join(updates)} WHERE id = ?",
                params,
            )
