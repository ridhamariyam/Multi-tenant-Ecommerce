"""The current brand's store theme: the published look, a draft, and version history.

Brand managers only; the brand comes from the token, never the path or body.
Every change goes into the brand's activity log (AUDITED). What a plan may
change is enforced in ThemeService.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.dependencies import AUDITED
from app.brands.dependencies import BrandManager
from app.core.database import get_db
from app.core.responses import ApiResponse, ok
from app.tenants.resolver import CurrentTenant
from app.subscriptions import entitlements
from app.subscriptions.constants import Feature
from app.themes import registry
from app.themes.schemas import Template, ThemeDocument, ThemeRead, ThemeVersionRead
from app.themes.service import ThemeService

router = APIRouter(prefix="/brand/theme", tags=["Brand Theme"], dependencies=AUDITED)


class DraftFromTemplate(BaseModel):
    template: Template


class GalleryTemplate(BaseModel):
    key: str
    name: str
    description: str
    current: bool
    # The plan lets this brand switch to it (the current template is always available).
    available: bool
    # The template level it belongs to: Default, Classic, Premium or Pro template.
    level: str


@router.get("/templates", response_model=ApiResponse[list[GalleryTemplate]], summary="Templates this store can choose")
async def gallery_templates(
    tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
) -> ApiResponse[list[GalleryTemplate]]:
    from app.charges.purchases import may_use
    from app.client_links.prices import LEVELS, level_of

    current = (await ThemeService(session, tenant).ensure()).template
    all_templates = await entitlements.has_feature(session, tenant.id, Feature.THEME_TEMPLATES_ALL)
    return ok(
        [
            GalleryTemplate(
                key=info.key,
                name=info.name,
                description=info.description,
                current=info.key == current,
                available=info.every_plan or info.key == current or (all_templates and await may_use(session, tenant.id, info.key)),
                level=LEVELS[level_of(info.key)][0],
            )
            for info in registry.gallery()
        ],
        message="Templates",
    )


@router.get("", response_model=ApiResponse[ThemeRead], summary="The store's published theme and draft")
async def get_theme(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)) -> ApiResponse[ThemeRead]:
    return ok(await ThemeService(session, tenant).read(), message="Theme")


@router.put("/draft", response_model=ApiResponse[ThemeRead], summary="Save the draft (theme editor)")
async def save_draft(
    document: ThemeDocument, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
) -> ApiResponse[ThemeRead]:
    return ok(await ThemeService(session, tenant).save_draft(document, user.id), message="Draft saved")


@router.post("/draft/template", response_model=ApiResponse[ThemeRead], summary="Start the draft from a template")
async def draft_from_template(
    data: DraftFromTemplate, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
) -> ApiResponse[ThemeRead]:
    return ok(await ThemeService(session, tenant).start_draft_from_template(data.template, user.id), message="Draft started")


@router.delete("/draft", response_model=ApiResponse[ThemeRead], summary="Discard the draft")
async def discard_draft(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)) -> ApiResponse[ThemeRead]:
    return ok(await ThemeService(session, tenant).discard_draft(), message="Draft discarded")


@router.post("/publish", response_model=ApiResponse[ThemeRead], summary="Publish the draft")
async def publish(tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)) -> ApiResponse[ThemeRead]:
    return ok(await ThemeService(session, tenant).publish(user.id), message="Theme published")


@router.get("/versions", response_model=ApiResponse[list[ThemeVersionRead]], summary="Published versions, newest first")
async def list_versions(
    tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
) -> ApiResponse[list[ThemeVersionRead]]:
    return ok(await ThemeService(session, tenant).versions(), message="Theme versions")


@router.post(
    "/versions/{version}/restore", response_model=ApiResponse[ThemeRead], summary="Copy an earlier version into the draft"
)
async def restore_version(
    version: int, tenant: CurrentTenant, user: BrandManager, session: AsyncSession = Depends(get_db)
) -> ApiResponse[ThemeRead]:
    return ok(await ThemeService(session, tenant).restore(version, user.id), message="Version restored to the draft")
