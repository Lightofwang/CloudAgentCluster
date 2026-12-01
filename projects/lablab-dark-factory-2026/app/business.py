"""Task-specific business module plug-in point.

After hackathon kick-off, the Builder seat implements task-specific domain logic
and routes here while keeping the FactoryFloor cockpit shell, state machine,
and mandates untouched.
"""

from __future__ import annotations

from fastapi import APIRouter

business_router = APIRouter(prefix="/api/task", tags=["task-plugin"])


@business_router.get("/info")
def get_task_plugin_info() -> dict[str, str]:
    """Return metadata for the task-specific plug-in module."""
    return {
        "module": "app.business",
        "mode": "scaffold",
        "message": "Ready for kick-off task logic without modifying cockpit shell.",
    }
