"""FastAPI application entrypoint for FactoryFloor."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Query, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.business import business_router
from app.db import (
    PROJECT_ROOT,
    get_connection,
    init_db,
    load_mandate_text,
    next_prefixed_id,
    record_event,
    row_to_work_item,
    utc_now_iso,
)
from app.schemas import (
    DeliverableOut,
    DeliverablesListOut,
    DeliverableUpdate,
    EventOut,
    EventsListOut,
    HealthOut,
    SeatOut,
    SeatsListOut,
    StageOut,
    StageResultIn,
    StagesListOut,
    WorkItemClaim,
    WorkItemCreate,
    WorkItemOut,
    WorkItemsListOut,
    WorkItemTransition,
)
from app.state_machine import (
    InvalidTransitionError,
    VALID_WORK_ITEM_STATUSES,
    derive_stage_status,
    validate_transition,
)

STATIC_DIR = PROJECT_ROOT / "static"
APP_VERSION = "1.0.0"


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db(seed=True)
    yield


app = FastAPI(
    title="FactoryFloor Command Cockpit",
    version=APP_VERSION,
    description="Multi-agent dark factory command cockpit & full-stack scaffold.",
    lifespan=lifespan,
)

app.include_router(business_router)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    messages = []
    for err in exc.errors():
        loc = ".".join(str(part) for part in err.get("loc", []) if part != "body")
        msg = err.get("msg", "Invalid parameter")
        messages.append(f"{loc}: {msg}" if loc else msg)
    detail = "; ".join(messages) if messages else "Invalid request parameters."
    return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"detail": detail})


@app.exception_handler(InvalidTransitionError)
async def invalid_transition_handler(_: Request, exc: InvalidTransitionError) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_409_CONFLICT, content={"detail": str(exc)})


@app.exception_handler(ValueError)
async def value_error_handler(_: Request, exc: ValueError) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content={"detail": str(exc)})


def _sync_seat_status(conn, seat_id: Optional[str]) -> None:
    """Update a seat's working/idle status based on its active claimed or in_progress items."""
    if not seat_id:
        return
    seat = conn.execute("SELECT seat_id, status FROM seats WHERE seat_id = ?;", (seat_id,)).fetchone()
    if not seat or seat["status"] == "blocked":
        return
    active_count = conn.execute(
        """
        SELECT COUNT(*) FROM work_items
        WHERE assignee = ? AND status IN ('claimed', 'in_progress');
        """,
        (seat_id,),
    ).fetchone()[0]
    next_status = "working" if active_count > 0 else "idle"
    conn.execute("UPDATE seats SET status = ? WHERE seat_id = ?;", (next_status, seat_id))


@app.get("/api/health", response_model=HealthOut)
def get_health() -> HealthOut:
    """Container and uptime health check."""
    return HealthOut(status="ok", version=APP_VERSION)


@app.get("/api/seats", response_model=SeatsListOut)
def list_seats() -> SeatsListOut:
    """List all agent seats with read-only mandate excerpts and contents."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT seat_id, display_name, mandate_path, status FROM seats ORDER BY rowid ASC;"
        ).fetchall()
        seats = []
        for row in rows:
            excerpt, content = load_mandate_text(row["mandate_path"])
            seats.append(
                SeatOut(
                    seat_id=row["seat_id"],
                    display_name=row["display_name"],
                    mandate_path=row["mandate_path"],
                    mandate_excerpt=excerpt,
                    mandate_content=content,
                    status=row["status"],
                )
            )
        return SeatsListOut(seats=seats)
    finally:
        conn.close()


@app.get("/api/seats/{seat_id}", response_model=SeatOut)
def get_seat(seat_id: str) -> SeatOut:
    """Fetch a single seat and its full read-only mandate."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT seat_id, display_name, mandate_path, status FROM seats WHERE seat_id = ?;",
            (seat_id,),
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail=f"Seat '{seat_id}' not found.")
        excerpt, content = load_mandate_text(row["mandate_path"])
        return SeatOut(
            seat_id=row["seat_id"],
            display_name=row["display_name"],
            mandate_path=row["mandate_path"],
            mandate_excerpt=excerpt,
            mandate_content=content,
            status=row["status"],
        )
    finally:
        conn.close()


@app.get("/api/work-items", response_model=WorkItemsListOut)
def list_work_items(
    item_status: Optional[str] = Query(default=None, alias="status"),
    assignee: Optional[str] = Query(default=None),
) -> WorkItemsListOut:
    """List work items with optional status and assignee filters."""
    if item_status is not None and item_status not in VALID_WORK_ITEM_STATUSES:
        raise HTTPException(status_code=400, detail=f"Invalid status filter '{item_status}'.")

    conn = get_connection()
    try:
        clauses = []
        params: list[str] = []
        if item_status is not None:
            clauses.append("status = ?")
            params.append(item_status)
        if assignee is not None:
            clauses.append("assignee = ?")
            params.append(assignee)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM work_items {where_sql} ORDER BY id ASC;",
            params,
        ).fetchall()
        return WorkItemsListOut(work_items=[WorkItemOut(**row_to_work_item(r)) for r in rows])
    finally:
        conn.close()


@app.post("/api/work-items", response_model=WorkItemOut, status_code=status.HTTP_201_CREATED)
def create_work_item(payload: WorkItemCreate) -> WorkItemOut:
    """Create a new queued work item for a stage."""
    title = payload.title.strip()
    description = payload.description.strip()
    stage_id = payload.stage_id.strip()
    if not title or not description or not stage_id:
        raise HTTPException(status_code=400, detail="title, description, and stage_id must not be blank.")

    conn = get_connection()
    try:
        stage = conn.execute("SELECT stage_id FROM stages WHERE stage_id = ?;", (stage_id,)).fetchone()
        if not stage:
            raise HTTPException(status_code=404, detail=f"Stage '{stage_id}' not found.")

        work_item_id = next_prefixed_id(conn, "work_items", "work_item_id", "wi-")
        now = utc_now_iso()
        conn.execute(
            """
            INSERT INTO work_items (
                work_item_id, title, description, stage_id, status, assignee,
                created_at, updated_at, handoff_notes
            ) VALUES (?, ?, ?, ?, 'queued', NULL, ?, ?, '[]');
            """,
            (work_item_id, title, description, stage_id, now, now),
        )
        record_event(
            conn,
            event_type="note",
            seat_id="planner",
            work_item_id=work_item_id,
            message=f"Created {work_item_id} ({title}) in {stage_id}.",
            created_at=now,
        )
        row = conn.execute(
            "SELECT * FROM work_items WHERE work_item_id = ?;", (work_item_id,)
        ).fetchone()
        conn.commit()
        return WorkItemOut(**row_to_work_item(row))
    finally:
        conn.close()


@app.post("/api/work-items/{work_item_id}/claim", response_model=WorkItemOut)
def claim_work_item(work_item_id: str, payload: WorkItemClaim) -> WorkItemOut:
    """Claim a queued work item for a seat. Returns 409 if not in queued status."""
    seat_id = payload.seat_id.strip()
    if not seat_id:
        raise HTTPException(status_code=400, detail="seat_id must not be blank.")

    conn = get_connection()
    try:
        item = conn.execute(
            "SELECT * FROM work_items WHERE work_item_id = ?;", (work_item_id,)
        ).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail=f"Work item '{work_item_id}' not found.")

        seat = conn.execute("SELECT seat_id FROM seats WHERE seat_id = ?;", (seat_id,)).fetchone()
        if not seat:
            raise HTTPException(status_code=404, detail=f"Seat '{seat_id}' not found.")

        if item["status"] != "queued":
            raise HTTPException(
                status_code=409,
                detail=f"Work item '{work_item_id}' cannot be claimed because its status is '{item['status']}', expected 'queued'.",
            )

        now = utc_now_iso()
        notes = json.loads(item["handoff_notes"])
        notes.append(f"{seat_id}: Claimed work item.")

        conn.execute(
            """
            UPDATE work_items
            SET status = 'claimed', assignee = ?, updated_at = ?, handoff_notes = ?
            WHERE work_item_id = ?;
            """,
            (seat_id, now, json.dumps(notes), work_item_id),
        )
        _sync_seat_status(conn, seat_id)
        record_event(
            conn,
            event_type="claim",
            seat_id=seat_id,
            work_item_id=work_item_id,
            message=f"{seat_id} claimed {work_item_id} ({item['title']}).",
            created_at=now,
        )
        updated = conn.execute(
            "SELECT * FROM work_items WHERE work_item_id = ?;", (work_item_id,)
        ).fetchone()
        conn.commit()
        return WorkItemOut(**row_to_work_item(updated))
    finally:
        conn.close()


@app.post("/api/work-items/{work_item_id}/transition", response_model=WorkItemOut)
def transition_work_item(work_item_id: str, payload: WorkItemTransition) -> WorkItemOut:
    """Transition a work item along allowed state machine edges and log handoff note."""
    to_status = payload.to_status.strip()
    note = payload.note.strip()

    conn = get_connection()
    try:
        item = conn.execute(
            "SELECT * FROM work_items WHERE work_item_id = ?;", (work_item_id,)
        ).fetchone()
        if not item:
            raise HTTPException(status_code=404, detail=f"Work item '{work_item_id}' not found.")

        current_status = item["status"]
        validate_transition(current_status, to_status)

        now = utc_now_iso()
        notes = json.loads(item["handoff_notes"])
        if note:
            notes.append(note)

        conn.execute(
            """
            UPDATE work_items
            SET status = ?, updated_at = ?, handoff_notes = ?
            WHERE work_item_id = ?;
            """,
            (to_status, now, json.dumps(notes), work_item_id),
        )
        _sync_seat_status(conn, item["assignee"])

        actor = item["assignee"] or "system"
        msg = f"{work_item_id} transitioned {current_status} -> {to_status}."
        if note:
            msg = f"{msg} Note: {note}"
        record_event(
            conn,
            event_type="transition",
            seat_id=actor,
            work_item_id=work_item_id,
            message=msg,
            created_at=now,
        )
        updated = conn.execute(
            "SELECT * FROM work_items WHERE work_item_id = ?;", (work_item_id,)
        ).fetchone()
        conn.commit()
        return WorkItemOut(**row_to_work_item(updated))
    finally:
        conn.close()


@app.get("/api/stages", response_model=StagesListOut)
def list_stages() -> StagesListOut:
    """Return all stages ordered by sort_order."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT stage_id, title, tests_total, tests_passed, tests_failed, status
            FROM stages ORDER BY sort_order ASC;
            """
        ).fetchall()
        return StagesListOut(stages=[StageOut(**dict(r)) for r in rows])
    finally:
        conn.close()


@app.post("/api/stages/{stage_id}/results", response_model=StageOut)
def report_stage_results(stage_id: str, payload: StageResultIn) -> StageOut:
    """Report stage test counts; validates passed + failed == total and derives stage status."""
    reported_by = payload.reported_by.strip()
    if not reported_by:
        raise HTTPException(status_code=400, detail="reported_by must not be blank.")

    next_status = derive_stage_status(
        tests_total=payload.tests_total,
        tests_passed=payload.tests_passed,
        tests_failed=payload.tests_failed,
    )

    conn = get_connection()
    try:
        stage = conn.execute(
            "SELECT stage_id FROM stages WHERE stage_id = ?;", (stage_id,)
        ).fetchone()
        if not stage:
            raise HTTPException(status_code=404, detail=f"Stage '{stage_id}' not found.")

        conn.execute(
            """
            UPDATE stages
            SET tests_total = ?, tests_passed = ?, tests_failed = ?, status = ?
            WHERE stage_id = ?;
            """,
            (
                payload.tests_total,
                payload.tests_passed,
                payload.tests_failed,
                next_status,
                stage_id,
            ),
        )
        record_event(
            conn,
            event_type="test_result",
            seat_id=reported_by,
            work_item_id=None,
            message=(
                f"{stage_id} results reported by {reported_by}: "
                f"{payload.tests_passed}/{payload.tests_total} passed, "
                f"{payload.tests_failed} failed (status: {next_status})."
            ),
        )
        updated = conn.execute(
            """
            SELECT stage_id, title, tests_total, tests_passed, tests_failed, status
            FROM stages WHERE stage_id = ?;
            """,
            (stage_id,),
        ).fetchone()
        conn.commit()
        return StageOut(**dict(updated))
    finally:
        conn.close()


@app.get("/api/events", response_model=EventsListOut)
def list_events(
    seat_id: Optional[str] = Query(default=None),
    event_type: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> EventsListOut:
    """List factory audit events in reverse chronological order."""
    conn = get_connection()
    try:
        clauses = []
        params: list[object] = []
        if seat_id is not None:
            clauses.append("seat_id = ?")
            params.append(seat_id)
        if event_type is not None:
            clauses.append("event_type = ?")
            params.append(event_type)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        rows = conn.execute(
            f"""
            SELECT event_id, event_type, seat_id, work_item_id, message, created_at
            FROM events {where_sql}
            ORDER BY created_at DESC, id DESC
            LIMIT ?;
            """,
            params,
        ).fetchall()
        return EventsListOut(events=[EventOut(**dict(r)) for r in rows])
    finally:
        conn.close()


@app.get("/api/deliverables", response_model=DeliverablesListOut)
def list_deliverables() -> DeliverablesListOut:
    """List the 5 fixed submission deliverables."""
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT key, label, value, verified
            FROM deliverables ORDER BY sort_order ASC;
            """
        ).fetchall()
        return DeliverablesListOut(
            deliverables=[
                DeliverableOut(
                    key=r["key"],
                    label=r["label"],
                    value=r["value"],
                    verified=bool(r["verified"]),
                )
                for r in rows
            ]
        )
    finally:
        conn.close()


@app.put("/api/deliverables/{key}", response_model=DeliverableOut)
def update_deliverable(key: str, payload: DeliverableUpdate) -> DeliverableOut:
    """Update value and verified status for a submission deliverable."""
    clean_value = payload.value.strip() if isinstance(payload.value, str) else None
    if clean_value == "":
        clean_value = None

    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT key, label FROM deliverables WHERE key = ?;", (key,)
        ).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail=f"Deliverable '{key}' not found.")

        conn.execute(
            "UPDATE deliverables SET value = ?, verified = ? WHERE key = ?;",
            (clean_value, 1 if payload.verified else 0, key),
        )
        record_event(
            conn,
            event_type="delivery",
            seat_id="verifier" if payload.verified else "planner",
            work_item_id=None,
            message=f"Updated deliverable '{key}' (verified={'true' if payload.verified else 'false'}).",
        )
        updated = conn.execute(
            "SELECT key, label, value, verified FROM deliverables WHERE key = ?;", (key,)
        ).fetchone()
        conn.commit()
        return DeliverableOut(
            key=updated["key"],
            label=updated["label"],
            value=updated["value"],
            verified=bool(updated["verified"]),
        )
    finally:
        conn.close()


if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/", include_in_schema=False)
def serve_index():
    """Serve the zero-build SPA command cockpit."""
    index_path = STATIC_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return JSONResponse({"detail": "Frontend not initialized yet."}, status_code=404)
