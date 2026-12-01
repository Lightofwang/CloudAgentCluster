"""Pydantic schemas for FactoryFloor REST API."""

from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class HealthOut(BaseModel):
    status: str
    version: str


class SeatOut(BaseModel):
    seat_id: str
    display_name: str
    mandate_path: str
    mandate_excerpt: str
    mandate_content: str
    status: str


class SeatsListOut(BaseModel):
    seats: list[SeatOut]


class WorkItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(..., min_length=1, max_length=4000)
    stage_id: str = Field(..., min_length=1, max_length=64)


class WorkItemClaim(BaseModel):
    seat_id: str = Field(..., min_length=1, max_length=64)


class WorkItemTransition(BaseModel):
    to_status: str = Field(..., min_length=1, max_length=32)
    note: str = Field(default="", max_length=2000)


class WorkItemOut(BaseModel):
    work_item_id: str
    title: str
    description: str
    stage_id: str
    status: str
    assignee: Optional[str] = None
    created_at: str
    updated_at: str
    handoff_notes: list[str]


class WorkItemsListOut(BaseModel):
    work_items: list[WorkItemOut]


class StageResultIn(BaseModel):
    tests_total: int
    tests_passed: int
    tests_failed: int
    reported_by: str = Field(..., min_length=1, max_length=64)


class StageOut(BaseModel):
    stage_id: str
    title: str
    tests_total: int
    tests_passed: int
    tests_failed: int
    status: str


class StagesListOut(BaseModel):
    stages: list[StageOut]


class EventOut(BaseModel):
    event_id: str
    event_type: str
    seat_id: str
    work_item_id: Optional[str] = None
    message: str
    created_at: str


class EventsListOut(BaseModel):
    events: list[EventOut]


class DeliverableUpdate(BaseModel):
    value: Optional[str] = Field(default=None, max_length=500)
    verified: bool = False


class DeliverableOut(BaseModel):
    key: str
    label: str
    value: Optional[str] = None
    verified: bool


class DeliverablesListOut(BaseModel):
    deliverables: list[DeliverableOut]
