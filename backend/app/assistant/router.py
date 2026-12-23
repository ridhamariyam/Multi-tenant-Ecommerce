"""The owner's assistant."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.assistant import service
from app.audit.dependencies import AUDITED
from app.brands.dependencies import BrandManager
from app.core.database import get_db
from app.core.responses import ApiResponse, ok
from app.tenants.resolver import CurrentTenant

router = APIRouter(prefix="/brand/assistant", tags=["Assistant"], dependencies=AUDITED)


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: str = Field(min_length=2, max_length=500)

    @field_validator("question")
    @classmethod
    def _strip(cls, value: str) -> str:
        if len(value.strip()) < 2:
            raise ValueError("must not be blank")
        return value.strip()


@router.get("", response_model=ApiResponse[dict], summary="Earlier questions, and how many are left this month")
async def earlier(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await service.require(session, tenant.id)
    return ok(await service.recent(session, tenant.id), message="Assistant")


@router.post("", response_model=ApiResponse[dict], summary="Ask about the store's own figures")
async def ask(data: Question, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)):
    await service.require(session, tenant.id)
    return ok(await service.ask(session, tenant.id, data.question, user.email), message="Answer")
