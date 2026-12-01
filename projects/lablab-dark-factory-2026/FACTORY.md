# FactoryFloor — Dark Factory Operations Manual (`FACTORY.md`)

FactoryFloor is a reusable multi-agent dark factory and command cockpit built for the Dark Factory Hackathon (Starfield Labs / Lablab.ai). It coordinates **3 autonomous agent seats** (**Planner**, **Builder**, **Verifier**) inside a **BAND Desktop** collaboration room to take an unseen hackathon specification from kick-off to verified, offline-runnable full-stack delivery.

---

## 1. Factory Architecture

```text
+-------------------------------------------------------------------+
|                        BAND Desktop Room                          |
|  [Kick-off Job Brief] ---> [Agent Seat Coordination & Handoffs]   |
+-------------+-----------------------+-----------------------+-----+
              |                       |                       |
              v                       v                       v
     +-----------------+     +-----------------+     +-----------------+
     |  Seat: Planner  |     |  Seat: Builder  |     | Seat: Verifier  |
     | mandates/       |     | mandates/       |     | mandates/       |
     |   planner.md    |     |   builder.md    |     |   verifier.md   |
     +--------+--------+     +--------+--------+     +--------+--------+
              |                       |                       |
              | POST /api/work-items  | claim & transition    | POST /api/stages/{id}/results
              |                       |                       | transition -> done / failed
              v                       v                       v
     +-----------------------------------------------------------------+
     |               FactoryFloor Command Cockpit (FastAPI)            |
     |  - REST API (/api/seats, /api/work-items, /api/stages,          |
     |              /api/events, /api/deliverables, /api/health)       |
     |  - State Machine Guard (queued -> claimed -> in_progress ->     |
     |                         review -> done / failed)                |
     |  - SQLite Persistence (factoryfloor.db)                         |
     |  - Zero-Build Static SPA Cockpit (static/index.html)            |
     +-----------------------------------------------------------------+
                                      |
                                      v
     +-----------------------------------------------------------------+
     |            Task Business Module (app/business.py)               |
     |  Plug-in module populated after kick-off while keeping the      |
     |  cockpit shell, state machine, and mandates unchanged.          |
     +-----------------------------------------------------------------+
```

---

## 2. Seat Division & Mandates

All mandates live in `mandates/` and are strictly **task-agnostic** (zero task-specific paths, field names, or error codes). The cockpit renders them read-only so task specifics never leak into seat mandates.

| Seat ID | Display Name | Mandate File | Primary Responsibility | Strict Boundary |
| :--- | :--- | :--- | :--- | :--- |
| `planner` | Planner | `mandates/planner.md` | Decompose job brief into stages & work items, define acceptance criteria, sequence dependencies | Never writes production code or alters test expectations |
| `builder` | Builder | `mandates/builder.md` | Claim queued items, implement application modules, run local checks, hand off to review | Never marks own work `done` without Verifier sign-off |
| `verifier` | Verifier | `mandates/verifier.md` | Run stage tests, verify offline Docker startup, report stage counts, audit deliverables | Never patches production business logic directly |

---

## 3. Work Item Lifecycle & Handoff Protocol

Every work item follows a strictly enforced state machine:

```text
queued ──▶ claimed ──▶ in_progress ──▶ review ──▶ done   (terminal)
  │           │             │            │
  └───────────┴─────────────┴────────────┴──────▶ failed (terminal)
```

1. **Planner** decomposes the job brief and creates work items (`POST /api/work-items`) starting in `queued`.
2. **Builder** claims a `queued` item (`POST /api/work-items/{id}/claim` with `{"seat_id": "builder"}`) -> `claimed`.
3. **Builder** begins implementation (`POST /api/work-items/{id}/transition` -> `in_progress`) and appends a handoff note.
4. **Builder** completes implementation and local sanity checks, then transitions to `review` with files touched and verification instructions.
5. **Verifier** runs stage verification, submits counts via `POST /api/stages/{stage_id}/results` (`tests_passed + tests_failed == tests_total`), and transitions the item to `done` (if passing) or `failed` (with reproduction details).
6. Every claim, transition, stage result, and deliverable update automatically appends an immutable entry to `/api/events`.

---

## 4. Using FactoryFloor with BAND Desktop at Kick-off

### Step A: Configure the BAND Room
1. Open **BAND Desktop** and create a new collaboration room for the hackathon run.
2. Add 3 coding agent seats configured with the free-tier / zero-paid-key model endpoints supported by BAND (never store credentials in the repository; pass any local configuration via environment variables).
3. Attach each seat's read-only mandate from `mandates/planner.md`, `mandates/builder.md`, and `mandates/verifier.md`.

### Step B: Paste the Kick-off Job Brief
1. Do **not** edit `mandates/*.md` with task details.
2. When the secret task is revealed, format the official specification, stage list, and acceptance criteria into a single **Job Brief** message and paste it into the BAND room as the kick-off prompt.
3. Instruct **Planner** to populate `/api/work-items` and **Builder** to implement task logic inside `app/business.py` (or dedicated task modules) while preserving the cockpit shell.

### Step C: Export BAND Room Logs for Submission
1. Keep the BAND room active and recording throughout the entire build window (demonstration videos must include BAND room footage).
2. At the end of the run, use BAND Desktop's **Export Room / Transcript** action to save the full room log (e.g., `band-room-export.json` or `band-room-export.md`) into the repository root or `deliverables/`.
3. Record the exported filename in the cockpit's **Deliverables** view (`PUT /api/deliverables/room_export`) and verify all 5 checklist items until the green **Ready to Submit** banner appears.

---

## 5. Local Startup, Reset & Offline Verification

```bash
# 1. Start the cockpit locally (port 8000)
uvicorn app.main:app --host 0.0.0.0 --port 8000

# 2. Reset database to deterministic demo state (for demo recording)
python3 scripts/reset_demo.py

# 3. Run automated unit tests (offline)
python3 -m unittest discover -s tests -v

# 4. Build and verify completely offline container
docker build -t factoryfloor:latest .
docker run --rm --network none -p 8000:8000 factoryfloor:latest
```
