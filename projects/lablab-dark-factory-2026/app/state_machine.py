"""Centralized work-item state machine and stage status derivation."""

from __future__ import annotations

VALID_WORK_ITEM_STATUSES: tuple[str, ...] = (
    "queued",
    "claimed",
    "in_progress",
    "review",
    "done",
    "failed",
)

TERMINAL_STATUSES: frozenset[str] = frozenset({"done", "failed"})

# Allowed forward transitions via POST /api/work-items/{id}/transition.
# Note: queued -> claimed happens exclusively through the /claim endpoint.
ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"failed"}),
    "claimed": frozenset({"in_progress", "failed"}),
    "in_progress": frozenset({"review", "failed"}),
    "review": frozenset({"done", "failed"}),
    "done": frozenset(),
    "failed": frozenset(),
}


class InvalidTransitionError(Exception):
    """Raised when a work-item transition violates state machine rules (HTTP 409)."""


def validate_transition(current_status: str, to_status: str) -> None:
    """Validate a state transition; raise ValueError (400) or InvalidTransitionError (409)."""
    if to_status not in VALID_WORK_ITEM_STATUSES:
        raise ValueError(
            f"Invalid target status '{to_status}'. Expected one of: {', '.join(VALID_WORK_ITEM_STATUSES)}."
        )
    if current_status in TERMINAL_STATUSES:
        raise InvalidTransitionError(
            f"Work item is in terminal status '{current_status}' and cannot transition to '{to_status}'."
        )
    allowed = ALLOWED_TRANSITIONS.get(current_status, frozenset())
    if to_status not in allowed:
        raise InvalidTransitionError(
            f"Illegal transition from '{current_status}' to '{to_status}'."
        )


def derive_stage_status(tests_total: int, tests_passed: int, tests_failed: int) -> str:
    """Validate test counts and derive stage status ('passed', 'failed', or 'running')."""
    if tests_total < 0 or tests_passed < 0 or tests_failed < 0:
        raise ValueError("Test counts must be non-negative integers.")
    if tests_passed + tests_failed != tests_total:
        raise ValueError(
            f"tests_passed ({tests_passed}) + tests_failed ({tests_failed}) must equal tests_total ({tests_total})."
        )
    if tests_failed > 0:
        return "failed"
    if tests_total > 0 and tests_passed == tests_total:
        return "passed"
    return "running"
