"""SQLite persistence layer.

Tables: users, vehicle_state, conversation_history, preferences,
tool_logs, agent_logs.

A thin sqlite3 wrapper is used intentionally (no ORM) so the schema and
queries are explicit and easy to review in a portfolio setting.
"""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

from app.config import settings

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id     TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

-- Vehicle state is a key/value store of JSON values. This keeps the
-- simulated vehicle flexible (nested values like per-window state) while
-- remaining queryable.
CREATE TABLE IF NOT EXISTS vehicle_state (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conversation_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL,
    session_id  TEXT NOT NULL,
    role        TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (user_id)
);
CREATE INDEX IF NOT EXISTS idx_history_session
    ON conversation_history (session_id, id);

CREATE TABLE IF NOT EXISTS preferences (
    user_id     TEXT NOT NULL,
    key         TEXT NOT NULL,
    value       TEXT NOT NULL,
    updated_at  TEXT NOT NULL,
    PRIMARY KEY (user_id, key),
    FOREIGN KEY (user_id) REFERENCES users (user_id)
);

CREATE TABLE IF NOT EXISTS tool_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     TEXT NOT NULL,
    tool_name   TEXT NOT NULL,
    arguments   TEXT NOT NULL,
    result      TEXT NOT NULL,
    success     INTEGER NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS agent_logs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL,
    agent       TEXT NOT NULL,
    action      TEXT NOT NULL,
    detail      TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS can_log (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    arbitration_id  INTEGER NOT NULL,
    name            TEXT NOT NULL,
    dlc             INTEGER NOT NULL,
    hex_data        TEXT NOT NULL,
    decoded         TEXT NOT NULL,
    timestamp       REAL NOT NULL,
    created_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_can_log_ts ON can_log (timestamp DESC);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn():
    conn = sqlite3.connect(settings.sqlite_path)
    conn.row_factory = sqlite3.Row
    try:
        with _lock:
            yield conn
            conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, name, created_at) VALUES (?, ?, ?)",
            (settings.default_user_id, "Driver", _now()),
        )


# ---------------------------------------------------------------- vehicle
def get_vehicle_state() -> dict:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM vehicle_state").fetchall()
    return {row["key"]: json.loads(row["value"]) for row in rows}


def set_vehicle_state(updates: dict) -> None:
    with get_conn() as conn:
        for key, value in updates.items():
            conn.execute(
                "INSERT INTO vehicle_state (key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, "
                "updated_at = excluded.updated_at",
                (key, json.dumps(value), _now()),
            )


# ---------------------------------------------------------------- history
def save_message(user_id: str, session_id: str, role: str, content: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO conversation_history (user_id, session_id, role, content, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (user_id, session_id, role, content, _now()),
        )


def get_recent_messages(session_id: str, limit: int) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT role, content FROM conversation_history "
            "WHERE session_id = ? ORDER BY id DESC LIMIT ?",
            (session_id, limit),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


def count_session_turns(session_id: str) -> int:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM conversation_history WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    return row["n"]


# ------------------------------------------------------------- preferences
def upsert_preference(user_id: str, key: str, value: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO preferences (user_id, key, value, updated_at) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(user_id, key) DO UPDATE SET value = excluded.value, "
            "updated_at = excluded.updated_at",
            (user_id, key, value, _now()),
        )


def get_preferences(user_id: str) -> dict:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT key, value FROM preferences WHERE user_id = ?", (user_id,)
        ).fetchall()
    return {row["key"]: row["value"] for row in rows}


# ------------------------------------------------------------------- logs
def log_tool(user_id: str, tool_name: str, arguments: dict, result: dict, success: bool) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO tool_logs (user_id, tool_name, arguments, result, success, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, tool_name, json.dumps(arguments), json.dumps(result), int(success), _now()),
        )


def log_agent(session_id: str, agent: str, action: str, detail: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO agent_logs (session_id, agent, action, detail, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (session_id, agent, action, detail, _now()),
        )


# --------------------------------------------------------------- can bus
def log_can_frame(arbitration_id: int, name: str, dlc: int,
                  hex_data: str, decoded: dict, timestamp: float) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO can_log (arbitration_id, name, dlc, hex_data, decoded, "
            "timestamp, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (arbitration_id, name, dlc, hex_data, json.dumps(decoded), timestamp, _now()),
        )


def get_can_log(limit: int = 50) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, arbitration_id, name, dlc, hex_data, decoded, timestamp, created_at "
            "FROM can_log ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [
        {
            "id": r["id"],
            "arbitration_id": f"0x{r['arbitration_id']:03X}",
            "name": r["name"],
            "dlc": r["dlc"],
            "hex_data": r["hex_data"],
            "decoded": json.loads(r["decoded"]),
            "timestamp": r["timestamp"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]
