"""SQLite persistence layer and deterministic demo seed for FactoryFloor."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB_PATH = PROJECT_ROOT / "factoryfloor.db"
MANDATES_DIR = PROJECT_ROOT / "mandates"


def get_db_path(override: Optional[str | Path] = None) -> Path:
    """Resolve active SQLite database file path."""
    if override is not None:
        return Path(override)
    env_path = os.environ.get("FACTORYFLOOR_DB_PATH")
    if env_path:
        return Path(env_path)
    return DEFAULT_DB_PATH


def utc_now_iso() -> str:
    """Return current UTC time formatted as ISO-8601 with Z suffix."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_connection(db_path: Optional[str | Path] = None) -> sqlite3.Connection:
    """Open a SQLite connection configured with Row factory and foreign keys."""
    resolved = get_db_path(db_path)
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def load_mandate_text(mandate_path: str) -> tuple[str, str]:
    """Read a seat's mandate markdown file and return (excerpt, full_content)."""
    full_path = PROJECT_ROOT / mandate_path
    if not full_path.exists():
        fallback = f"Mandate file not found at {mandate_path}."
        return fallback, fallback

    content = full_path.read_text(encoding="utf-8").strip()
    lines = [line.strip() for line in content.splitlines()]
    excerpt = ""
    for line in lines:
        if not line or line.startswith("#") or line.startswith("-") or line[0].isdigit():
            continue
        excerpt = line
        break
    if not excerpt:
        excerpt = lines[0] if lines else ""
    if len(excerpt) > 160:
        excerpt = excerpt[:157].rstrip() + "..."
    return excerpt, content


def create_schema(conn: sqlite3.Connection) -> None:
    """Create database tables if they do not already exist."""
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS seats (
            seat_id TEXT PRIMARY KEY,
            display_name TEXT NOT NULL,
            mandate_path TEXT NOT NULL,
            status TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS stages (
            stage_id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            sort_order INTEGER NOT NULL,
            tests_total INTEGER NOT NULL,
            tests_passed INTEGER NOT NULL,
            tests_failed INTEGER NOT NULL,
            status TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS work_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            work_item_id TEXT UNIQUE NOT NULL,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            stage_id TEXT NOT NULL,
            status TEXT NOT NULL,
            assignee TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            handoff_notes TEXT NOT NULL,
            FOREIGN KEY (stage_id) REFERENCES stages(stage_id),
            FOREIGN KEY (assignee) REFERENCES seats(seat_id)
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT UNIQUE NOT NULL,
            event_type TEXT NOT NULL,
            seat_id TEXT NOT NULL,
            work_item_id TEXT,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS deliverables (
            key TEXT PRIMARY KEY,
            label TEXT NOT NULL,
            sort_order INTEGER NOT NULL,
            value TEXT,
            verified INTEGER NOT NULL DEFAULT 0
        );
        """
    )


def seed_demo_data(conn: sqlite3.Connection) -> None:
    """Populate deterministic demo data (3 seats, 6 work items, 4 stages, 5 deliverables)."""
    seats = [
        ("planner", "Planner", "mandates/planner.md", "idle"),
        ("builder", "Builder", "mandates/builder.md", "working"),
        ("verifier", "Verifier", "mandates/verifier.md", "idle"),
    ]
    conn.executemany(
        "INSERT INTO seats (seat_id, display_name, mandate_path, status) VALUES (?, ?, ?, ?);",
        seats,
    )

    stages = [
        ("stage-1", "Stage 1 — Core API & Persistence", 1, 8, 8, 0, "passed"),
        ("stage-2", "Stage 2 — Pipeline State Machine", 2, 10, 10, 0, "passed"),
        ("stage-3", "Stage 3 — Verification & Edge Cases", 3, 12, 11, 1, "failed"),
        ("stage-4", "Stage 4 — Offline Container & Delivery", 4, 6, 0, 0, "pending"),
    ]
    conn.executemany(
        """
        INSERT INTO stages (
            stage_id, title, sort_order, tests_total, tests_passed, tests_failed, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?);
        """,
        stages,
    )

    work_items = [
        (
            "wi-001",
            "Initialize factory SQLite schema & deterministic seed",
            "Create local SQLite tables for seats, stages, work items, events, and deliverables with reproducible seed state.",
            "stage-1",
            "done",
            "builder",
            "2026-12-14T09:00:00Z",
            "2026-12-14T09:45:00Z",
            json.dumps(
                [
                    "Planner: Scoped schema and deterministic seed constraints.",
                    "Builder: Implemented SQLite schema and startup seeding.",
                    "Verifier: All 8 Stage 1 persistence checks passed.",
                ]
            ),
        ),
        (
            "wi-002",
            "Enforce work-item pipeline state machine",
            "Centralize transition guards (queued -> claimed -> in_progress -> review -> done / failed) with 409 conflict checks.",
            "stage-2",
            "done",
            "builder",
            "2026-12-14T09:10:00Z",
            "2026-12-14T10:30:00Z",
            json.dumps(
                [
                    "Builder: Implemented transition guard module and event audit logging.",
                    "Verifier: Verified all legal and illegal transition paths (10/10 passed).",
                ]
            ),
        ),
        (
            "wi-003",
            "Build stage result validation & status derivation",
            "Validate tests_passed + tests_failed == tests_total and derive stage passed/failed/running badges.",
            "stage-2",
            "review",
            "builder",
            "2026-12-14T10:35:00Z",
            "2026-12-14T11:15:00Z",
            json.dumps(
                [
                    "Builder: Added count sum checks and stage status derivation; ready for Verifier review."
                ]
            ),
        ),
        (
            "wi-004",
            "Harden invalid payload & conflict error responses",
            "Ensure all 400, 404, and 409 error paths return uniform JSON detail payloads without stack traces.",
            "stage-3",
            "in_progress",
            "builder",
            "2026-12-14T11:20:00Z",
            "2026-12-14T11:50:00Z",
            json.dumps(
                [
                    "Builder: Investigating 1 failing edge-case assertion reported in Stage 3 run."
                ]
            ),
        ),
        (
            "wi-005",
            "Audit offline container build with network disabled",
            "Build container image and verify service startup and health probe under --network none.",
            "stage-3",
            "claimed",
            "verifier",
            "2026-12-14T11:55:00Z",
            "2026-12-14T12:05:00Z",
            json.dumps(
                [
                    "Verifier: Claimed offline container verification work item."
                ]
            ),
        ),
        (
            "wi-006",
            "Verify submission deliverables & BAND room transcript",
            "Confirm repo URL, FACTORY.md, BAND room export filename, demo video filename, and container readiness.",
            "stage-4",
            "queued",
            None,
            "2026-12-14T12:10:00Z",
            "2026-12-14T12:10:00Z",
            json.dumps([]),
        ),
    ]
    conn.executemany(
        """
        INSERT INTO work_items (
            work_item_id, title, description, stage_id, status, assignee,
            created_at, updated_at, handoff_notes
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
        """,
        work_items,
    )

    deliverables = [
        ("repo_url", "Repository URL", 1, "https://github.com/factoryfloor/lablab-dark-factory-2026", 1),
        ("factory_doc", "FACTORY.md Documentation", 2, "FACTORY.md", 1),
        ("room_export", "BAND Room Export Filename", 3, "band-room-export.json", 0),
        ("demo_video", "Demo Video Filename", 4, None, 0),
        ("service_container", "Offline Service Container", 5, "factoryfloor:latest", 0),
    ]
    conn.executemany(
        """
        INSERT INTO deliverables (key, label, sort_order, value, verified)
        VALUES (?, ?, ?, ?, ?);
        """,
        deliverables,
    )

    events = [
        ("evt-001", "note", "planner", "wi-001", "Decomposed kick-off brief into 4 stages and 6 initial work items.", "2026-12-14T09:00:00Z"),
        ("evt-002", "test_result", "verifier", None, "Stage 1 results reported: 8/8 tests passed (status: passed).", "2026-12-14T09:45:00Z"),
        ("evt-003", "transition", "verifier", "wi-002", "wi-002 transitioned review -> done after Stage 2 verification.", "2026-12-14T10:30:00Z"),
        ("evt-004", "test_result", "verifier", None, "Stage 2 results reported: 10/10 tests passed (status: passed).", "2026-12-14T10:31:00Z"),
        ("evt-005", "transition", "builder", "wi-003", "wi-003 transitioned in_progress -> review for Verifier check.", "2026-12-14T11:15:00Z"),
        ("evt-006", "test_result", "verifier", None, "Stage 3 results reported: 11/12 passed, 1 failed (status: failed).", "2026-12-14T11:40:00Z"),
        ("evt-007", "claim", "verifier", "wi-005", "verifier claimed wi-005 (Audit offline container build with network disabled).", "2026-12-14T12:05:00Z"),
        ("evt-008", "delivery", "planner", None, "Updated deliverable 'factory_doc' (verified=true).", "2026-12-14T12:12:00Z"),
    ]
    conn.executemany(
        """
        INSERT INTO events (event_id, event_type, seat_id, work_item_id, message, created_at)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        events,
    )


def init_db(db_path: Optional[str | Path] = None, seed: bool = True) -> None:
    """Ensure tables exist and seed deterministic demo data if empty."""
    conn = get_connection(db_path)
    try:
        create_schema(conn)
        if seed:
            count = conn.execute("SELECT COUNT(*) FROM seats;").fetchone()[0]
            if count == 0:
                seed_demo_data(conn)
        conn.commit()
    finally:
        conn.close()


def reset_demo_data(db_path: Optional[str | Path] = None) -> None:
    """Clear all rows and restore deterministic demo seed data."""
    conn = get_connection(db_path)
    try:
        create_schema(conn)
        conn.execute("DELETE FROM work_items;")
        conn.execute("DELETE FROM events;")
        conn.execute("DELETE FROM deliverables;")
        conn.execute("DELETE FROM stages;")
        conn.execute("DELETE FROM seats;")
        conn.execute("DELETE FROM sqlite_sequence;")
        seed_demo_data(conn)
        conn.commit()
    finally:
        conn.close()


def next_prefixed_id(conn: sqlite3.Connection, table: str, id_col: str, prefix: str) -> str:
    """Generate the next sequential readable identifier like wi-007 or evt-009."""
    rows = conn.execute(f"SELECT {id_col} FROM {table};").fetchall()
    max_num = 0
    for row in rows:
        raw = str(row[0])
        if raw.startswith(prefix):
            suffix = raw[len(prefix) :]
            if suffix.isdigit():
                max_num = max(max_num, int(suffix))
    return f"{prefix}{max_num + 1:03d}"


def record_event(
    conn: sqlite3.Connection,
    event_type: str,
    seat_id: str,
    message: str,
    work_item_id: Optional[str] = None,
    created_at: Optional[str] = None,
) -> dict[str, Any]:
    """Insert an audit event row inside the caller's open transaction."""
    event_id = next_prefixed_id(conn, "events", "event_id", "evt-")
    ts = created_at or utc_now_iso()
    conn.execute(
        """
        INSERT INTO events (event_id, event_type, seat_id, work_item_id, message, created_at)
        VALUES (?, ?, ?, ?, ?, ?);
        """,
        (event_id, event_type, seat_id, work_item_id, message, ts),
    )
    return {
        "event_id": event_id,
        "event_type": event_type,
        "seat_id": seat_id,
        "work_item_id": work_item_id,
        "message": message,
        "created_at": ts,
    }


def row_to_work_item(row: sqlite3.Row) -> dict[str, Any]:
    """Serialize a work_items SQLite row to API dictionary."""
    return {
        "work_item_id": row["work_item_id"],
        "title": row["title"],
        "description": row["description"],
        "stage_id": row["stage_id"],
        "status": row["status"],
        "assignee": row["assignee"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "handoff_notes": json.loads(row["handoff_notes"]),
    }
