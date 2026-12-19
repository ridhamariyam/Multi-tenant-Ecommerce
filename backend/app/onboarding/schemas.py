from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ApplicationSave(BaseModel):
    """Answers for one or more steps; each step given replaces that step's answers."""

    answers: dict[str, dict[str, Any]] = Field(default_factory=dict)
    plan_code: Literal["BASIC", "PRO"] | None = None
    billing_period: Literal["monthly", "yearly"] | None = None


class ApplicationRead(BaseModel):
    status: str
    answers: dict[str, Any]
    plan_code: str | None
    billing_period: str
    review_note: str | None
    submitted_at: datetime | None
    live_at: datetime | None
    missing: list[str]
    product_limit: int
    paid: bool = False  # the plan is paid, so sending again after changes needs no new payment


class ApplicationRow(BaseModel):
    brand_id: UUID
    brand_name: str
    subdomain: str | None
    owner_name: str | None
    owner_email: str | None
    owner_phone: str | None
    status: str
    plan_code: str | None
    billing_period: str
    paid: bool
    submitted_at: datetime | None
    live_at: datetime | None


class ApplicationDetail(ApplicationRow):
    answers: dict[str, Any]
    review_note: str | None
    set_up_at: datetime | None
    missing: list[str]


class ApplicationsSummary(BaseModel):
    waiting: int
    live_last_7_days: int
    revenue_this_month: int  # paise


class ChangesRequest(BaseModel):
    note: str = Field(min_length=3, max_length=2000)
