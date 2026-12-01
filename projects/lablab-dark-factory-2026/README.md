# FactoryFloor — Multi-Agent Dark Factory Command Cockpit

FactoryFloor is an offline-ready multi-agent dark factory command cockpit and full-stack web scaffold built for the **Dark Factory Hackathon (Starfield Labs / Lablab.ai)**.

## Components

- **`mandates/`**: Three strictly task-agnostic seat mandates (`planner.md`, `builder.md`, `verifier.md`).
- **`FACTORY.md`**: Dark factory operations manual covering architecture, seat handoffs, BAND Desktop room setup, and room transcript export.
- **`app/`**: FastAPI REST backend with SQLite persistence (`factoryfloor.db`), centralized work-item state machine (`queued -> claimed -> in_progress -> review -> done / failed`), stage verification count checks, reverse-chronological event audit stream, and plug-in task module (`app/business.py`).
- **`static/`**: Zero-build, zero-CDN responsive dark-mode SPA cockpit (`Overview`, `Pipeline`, `Stages`, `Deliverables`).
- **`scripts/reset_demo.py`**: One-command reset to deterministic demo state.
- **`tests/`**: Offline `unittest` suite covering state machine rules, API endpoints, mandate task-agnostic checks, and static asset integrity.

## Quickstart

```bash
# Run locally on port 8000
uvicorn app.main:app --host 0.0.0.0 --port 8000

# Reset database to deterministic demo seed
python3 scripts/reset_demo.py

# Run automated unit tests
python3 -m unittest discover -s tests -v
```

## Offline Container Verification

```bash
docker build -t factoryfloor:latest .
docker run --rm --network none -p 8000:8000 factoryfloor:latest
```
