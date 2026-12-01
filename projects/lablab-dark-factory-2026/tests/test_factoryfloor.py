"""Unit and API tests for FactoryFloor dark factory cockpit."""

from __future__ import annotations

import os
import re
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.db import PROJECT_ROOT, init_db, reset_demo_data
from app.main import app
from app.state_machine import (
    InvalidTransitionError,
    derive_stage_status,
    validate_transition,
)


class FactoryFloorTestCase(unittest.TestCase):
    """Comprehensive offline test suite using isolated temporary SQLite databases."""

    def setUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp_dir.name) / "test_factoryfloor.db"
        self._prev_env = os.environ.get("FACTORYFLOOR_DB_PATH")
        os.environ["FACTORYFLOOR_DB_PATH"] = str(self.db_path)
        init_db(self.db_path, seed=True)
        self.client = TestClient(app)

    def tearDown(self) -> None:
        if self._prev_env is None:
            os.environ.pop("FACTORYFLOOR_DB_PATH", None)
        else:
            os.environ["FACTORYFLOOR_DB_PATH"] = self._prev_env
        self._tmp_dir.cleanup()

    def test_health_and_seed_integrity(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok", "version": "1.0.0"})

        seats = self.client.get("/api/seats").json()["seats"]
        self.assertEqual([s["seat_id"] for s in seats], ["planner", "builder", "verifier"])
        for seat in seats:
            self.assertIn(seat["status"], {"idle", "working", "blocked"})
            self.assertTrue(len(seat["mandate_excerpt"]) > 10)
            self.assertTrue(len(seat["mandate_content"]) > 40)

        work_items = self.client.get("/api/work-items").json()["work_items"]
        self.assertEqual(len(work_items), 6)

        stages = self.client.get("/api/stages").json()["stages"]
        self.assertEqual(len(stages), 4)

        deliverables = self.client.get("/api/deliverables").json()["deliverables"]
        self.assertEqual(
            [d["key"] for d in deliverables],
            ["repo_url", "factory_doc", "room_export", "demo_video", "service_container"],
        )

        events = self.client.get("/api/events").json()["events"]
        self.assertEqual(len(events), 8)

    def test_state_machine_unit_rules(self) -> None:
        # Legal transitions
        validate_transition("claimed", "in_progress")
        validate_transition("in_progress", "review")
        validate_transition("review", "done")
        for non_terminal in ("queued", "claimed", "in_progress", "review"):
            validate_transition(non_terminal, "failed")

        # Illegal transitions
        for src, dst in [
            ("queued", "done"),
            ("queued", "in_progress"),
            ("queued", "review"),
            ("claimed", "review"),
            ("claimed", "done"),
            ("in_progress", "done"),
            ("review", "in_progress"),
            ("done", "failed"),
            ("done", "queued"),
            ("failed", "queued"),
            ("failed", "done"),
        ]:
            with self.assertRaises(InvalidTransitionError):
                validate_transition(src, dst)

        with self.assertRaises(ValueError):
            validate_transition("queued", "nonexistent_status")

    def test_work_item_lifecycle_and_409_conflicts(self) -> None:
        # Create a new queued work item
        create_resp = self.client.post(
            "/api/work-items",
            json={
                "title": "Verify offline health endpoint",
                "description": "Ensure health probe works without network.",
                "stage_id": "stage-4",
            },
        )
        self.assertEqual(create_resp.status_code, 201)
        created = create_resp.json()
        wid = created["work_item_id"]
        self.assertEqual(created["status"], "queued")
        self.assertIsNone(created["assignee"])

        # Illegal queued -> done must return 409
        illegal = self.client.post(
            f"/api/work-items/{wid}/transition",
            json={"to_status": "done", "note": "Skip pipeline"},
        )
        self.assertEqual(illegal.status_code, 409)
        self.assertIn("detail", illegal.json())

        # Claim queued item
        claim_resp = self.client.post(
            f"/api/work-items/{wid}/claim",
            json={"seat_id": "builder"},
        )
        self.assertEqual(claim_resp.status_code, 200)
        self.assertEqual(claim_resp.json()["status"], "claimed")
        self.assertEqual(claim_resp.json()["assignee"], "builder")

        # Claim conflict on already claimed item -> 409
        reclaim_resp = self.client.post(
            f"/api/work-items/{wid}/claim",
            json={"seat_id": "verifier"},
        )
        self.assertEqual(reclaim_resp.status_code, 409)

        # Walk claimed -> in_progress -> review -> done
        for to_status, note in [
            ("in_progress", "Started implementation."),
            ("review", "Ready for verifier."),
            ("done", "All checks verified."),
        ]:
            tr = self.client.post(
                f"/api/work-items/{wid}/transition",
                json={"to_status": to_status, "note": note},
            )
            self.assertEqual(tr.status_code, 200)
            self.assertEqual(tr.json()["status"], to_status)
            self.assertIn(note, tr.json()["handoff_notes"])

        # Terminal state 'done' cannot transition further -> 409
        after_done = self.client.post(
            f"/api/work-items/{wid}/transition",
            json={"to_status": "failed", "note": "Too late"},
        )
        self.assertEqual(after_done.status_code, 409)

    def test_failed_terminal_state_guard(self) -> None:
        # wi-006 starts queued; transition directly to failed is allowed
        resp = self.client.post(
            "/api/work-items/wi-006/transition",
            json={"to_status": "failed", "note": "Blocked on missing export."},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["status"], "failed")

        # Cannot transition out of failed -> 409
        retry = self.client.post(
            "/api/work-items/wi-006/transition",
            json={"to_status": "in_progress", "note": "Retry"},
        )
        self.assertEqual(retry.status_code, 409)

        # Cannot claim failed item -> 409
        claim = self.client.post(
            "/api/work-items/wi-006/claim",
            json={"seat_id": "builder"},
        )
        self.assertEqual(claim.status_code, 409)

    def test_stage_result_validation_and_derivation(self) -> None:
        self.assertEqual(derive_stage_status(5, 5, 0), "passed")
        self.assertEqual(derive_stage_status(5, 4, 1), "failed")
        self.assertEqual(derive_stage_status(0, 0, 0), "running")

        # Sum mismatch returns 400
        bad = self.client.post(
            "/api/stages/stage-3/results",
            json={
                "tests_total": 12,
                "tests_passed": 10,
                "tests_failed": 1,
                "reported_by": "verifier",
            },
        )
        self.assertEqual(bad.status_code, 400)
        self.assertIn("detail", bad.json())

        # Negative count returns 400
        neg = self.client.post(
            "/api/stages/stage-3/results",
            json={
                "tests_total": 5,
                "tests_passed": -1,
                "tests_failed": 6,
                "reported_by": "verifier",
            },
        )
        self.assertEqual(neg.status_code, 400)

        # Valid update to all passed
        good = self.client.post(
            "/api/stages/stage-3/results",
            json={
                "tests_total": 12,
                "tests_passed": 12,
                "tests_failed": 0,
                "reported_by": "verifier",
            },
        )
        self.assertEqual(good.status_code, 200)
        self.assertEqual(good.json()["status"], "passed")

        # Unknown stage returns 404
        missing = self.client.post(
            "/api/stages/stage-999/results",
            json={
                "tests_total": 1,
                "tests_passed": 1,
                "tests_failed": 0,
                "reported_by": "verifier",
            },
        )
        self.assertEqual(missing.status_code, 404)

    def test_deliverables_update_and_reflection(self) -> None:
        put_resp = self.client.put(
            "/api/deliverables/demo_video",
            json={"value": "factoryfloor-demo-2026.mp4", "verified": True},
        )
        self.assertEqual(put_resp.status_code, 200)
        self.assertEqual(put_resp.json()["value"], "factoryfloor-demo-2026.mp4")
        self.assertTrue(put_resp.json()["verified"])

        list_resp = self.client.get("/api/deliverables")
        self.assertEqual(list_resp.status_code, 200)
        by_key = {d["key"]: d for d in list_resp.json()["deliverables"]}
        self.assertEqual(by_key["demo_video"]["value"], "factoryfloor-demo-2026.mp4")
        self.assertTrue(by_key["demo_video"]["verified"])

        not_found = self.client.put(
            "/api/deliverables/unknown_key",
            json={"value": "x", "verified": True},
        )
        self.assertEqual(not_found.status_code, 404)

    def test_filters_and_events_reverse_order(self) -> None:
        filtered = self.client.get("/api/work-items", params={"status": "done", "assignee": "builder"})
        self.assertEqual(filtered.status_code, 200)
        items = filtered.json()["work_items"]
        self.assertEqual(len(items), 2)
        self.assertTrue(all(i["status"] == "done" and i["assignee"] == "builder" for i in items))

        self.client.post("/api/work-items/wi-006/claim", json={"seat_id": "planner"})
        events = self.client.get("/api/events", params={"seat_id": "planner", "event_type": "claim", "limit": 5})
        self.assertEqual(events.status_code, 200)
        ev_list = events.json()["events"]
        self.assertEqual(len(ev_list), 1)
        self.assertEqual(ev_list[0]["work_item_id"], "wi-006")

    def test_reset_demo_data_restores_seed(self) -> None:
        self.client.post("/api/work-items/wi-006/claim", json={"seat_id": "builder"})
        self.client.put("/api/deliverables/demo_video", json={"value": "tmp.mp4", "verified": True})
        reset_demo_data(self.db_path)

        items = self.client.get("/api/work-items").json()["work_items"]
        wi6 = next(i for i in items if i["work_item_id"] == "wi-006")
        self.assertEqual(wi6["status"], "queued")
        self.assertIsNone(wi6["assignee"])

        delivs = self.client.get("/api/deliverables").json()["deliverables"]
        demo = next(d for d in delivs if d["key"] == "demo_video")
        self.assertIsNone(demo["value"])
        self.assertFalse(demo["verified"])

    def test_static_frontend_served_and_offline_clean(self) -> None:
        for path in ("/", "/static/styles.css", "/static/app.js"):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200)
            self.assertNotRegex(resp.text, r"https?://")

    def test_mandates_are_task_agnostic(self) -> None:
        forbidden_patterns = [
            r"/api/",
            r"work_item_id",
            r"stage_id",
            r"tests_total",
            r"handoff_notes",
            r"\b409\b",
            r"\b400\b",
            r"\b404\b",
            r"sqlite",
            r"fastapi",
        ]
        mandate_files = sorted((PROJECT_ROOT / "mandates").glob("*.md"))
        self.assertEqual(len(mandate_files), 3)
        for path in mandate_files:
            content = path.read_text(encoding="utf-8")
            for pattern in forbidden_patterns:
                self.assertIsNone(
                    re.search(pattern, content, flags=re.IGNORECASE),
                    msg=f"Mandate {path.name} contains forbidden task-specific pattern '{pattern}'",
                )


if __name__ == "__main__":
    unittest.main()
