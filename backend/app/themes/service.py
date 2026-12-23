"""A brand's store theme: read, draft, publish, discard, restore, apply a template.

The brand is the resolved tenant, never a request field. Plans decide what may
change (enforced here, the console only mirrors it):
- theme_editor: save a draft, publish it, restore an earlier version.
- theme_templates_all: use any template; without it only Classic, or the
  template the store already has (a downgrade never breaks a live store).
Anyone may discard a draft (it loses nothing that is live), and every brand
can still pick Classic from the store settings (apply_template, published).
A platform operator may assign any registered template (assign_by_operator).

Versions written before schema 2 (the retired templates) stay in the history
but can't be restored: their sections no longer exist.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.error_codes import ThemeErrorCode
from app.core.exceptions import ConflictError, NotFoundError
from app.stores.models import Store
from app.subscriptions import entitlements
from app.subscriptions.constants import Feature
from app.tenants.models import Tenant
from app.themes.constants import CLASSIC, LEGACY_THEMES, SCHEMA_VERSION, TEMPLATES, VERSION_HISTORY_LIMIT
from app.themes.models import StoreTheme, StoreThemeVersion
from app.themes.presets import preset
from app.themes.schemas import ThemeDocument, ThemeRead, ThemeVersionRead


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _dump(document: ThemeDocument) -> dict[str, Any]:
    return document.model_dump(mode="json")


def template_for_store_theme(theme: str | None) -> str:
    """The template a stores.theme value draws (retired and legacy names included)."""
    if theme in TEMPLATES:
        return theme
    return LEGACY_THEMES.get(theme or "", CLASSIC)


def _current_schema(document: dict[str, Any] | None) -> bool:
    return bool(document) and document.get("schema_version") == SCHEMA_VERSION


async def published_document(session: AsyncSession, tenant: Tenant, store: Store) -> dict[str, Any]:
    """What shoppers see. Creates the theme on first use (from the store's template)."""
    row = await ThemeService(session, tenant).ensure(store)
    if _current_schema(row.published):
        return row.published
    # Not reachable after migration e2a4c6e8f0b1; never serve a shape the storefront can't draw.
    return _dump(ThemeDocument.model_validate(preset(template_for_store_theme(row.template))))


async def private_document(session: AsyncSession, tenant: Tenant) -> dict[str, Any] | None:
    """The template being built privately, for whoever holds the store's private link."""
    document = await session.scalar(select(StoreTheme.private_build).where(StoreTheme.tenant_id == tenant.id))
    return document if _current_schema(document) else None


class ThemeService:
    def __init__(self, session: AsyncSession, tenant: Tenant) -> None:
        self.session = session
        self.tenant = tenant

    # ---------------------------------------------------------------- reads

    async def _store(self) -> Store:
        from app.stores.service import StoreService

        return await StoreService(self.session, self.tenant).get()

    async def _row(self) -> StoreTheme | None:
        return await self.session.scalar(select(StoreTheme).where(StoreTheme.tenant_id == self.tenant.id))

    async def ensure(self, store: Store | None = None, *, commit: bool = True) -> StoreTheme:
        """This brand's theme row; a store from before the engine gets its template's preset."""
        row = await self._row()
        if row is not None:
            return row
        store = store or await self._store()
        document = _dump(ThemeDocument.model_validate(preset(template_for_store_theme(store.theme))))
        now = _now()
        try:
            async with self.session.begin_nested():
                row = StoreTheme(
                    tenant_id=self.tenant.id,
                    template=document["template"],
                    published=document,
                    published_version=1,
                    published_at=now,
                )
                self.session.add(row)
                await self.session.flush()
                self.session.add(self._version(1, document, "created", None, now))
                await self.session.flush()
        except IntegrityError:
            # Another request created it first.
            row = await self._row()
            if row is None:
                raise
            return row
        if commit:
            await self.session.commit()
        return row

    async def read(self) -> ThemeRead:
        row = await self.ensure()
        return ThemeRead(
            template=row.template,
            published=ThemeDocument.model_validate(row.published),
            draft=ThemeDocument.model_validate(row.draft) if row.draft is not None else None,
            published_version=row.published_version,
            published_at=row.published_at,
            draft_updated_at=row.draft_updated_at,
            editable=await entitlements.has_feature(self.session, self.tenant.id, Feature.THEME_EDITOR),
        )

    async def versions(self) -> list[ThemeVersionRead]:
        row = await self.ensure()
        rows = await self.session.scalars(
            select(StoreThemeVersion)
            .where(StoreThemeVersion.tenant_id == self.tenant.id)
            .order_by(StoreThemeVersion.version.desc())
            .limit(VERSION_HISTORY_LIMIT)
        )
        return [
            ThemeVersionRead(
                version=v.version,
                template=v.template,
                source=v.source,
                created_at=v.created_at,
                created_by_user_id=v.created_by_user_id,
                current=v.version == row.published_version,
                restorable=_current_schema(v.document),
            )
            for v in rows
        ]

    # ---------------------------------------------------------------- writes

    async def save_draft(self, document: ThemeDocument, user_id: uuid.UUID | None) -> ThemeRead:
        await entitlements.require_feature(self.session, self.tenant.id, Feature.THEME_EDITOR)
        row = await self.ensure()
        await self._allow_template(row, document.template)
        self._set_draft(row, _dump(document), user_id)
        await self.session.commit()
        return await self.read()

    async def discard_draft(self) -> ThemeRead:
        row = await self.ensure()
        self._set_draft(row, None, None)
        await self.session.commit()
        return await self.read()

    async def publish(self, user_id: uuid.UUID | None) -> ThemeRead:
        await entitlements.require_feature(self.session, self.tenant.id, Feature.THEME_EDITOR)
        row = await self.ensure()
        if row.draft is None:
            raise ConflictError("There is no draft to publish", error_code=ThemeErrorCode.NO_DRAFT)
        # Checked again: the plan may have changed since the draft was saved.
        document = ThemeDocument.model_validate(row.draft)
        await self._allow_template(row, document.template)
        await self._publish(row, _dump(document), "publish", user_id)
        self._set_draft(row, None, None)
        await self.session.commit()
        return await self.read()

    async def restore(self, version: int, user_id: uuid.UUID | None) -> ThemeRead:
        """Copy an earlier published version into the draft (publish makes it live)."""
        await entitlements.require_feature(self.session, self.tenant.id, Feature.THEME_EDITOR)
        row = await self.ensure()
        old = await self.session.scalar(
            select(StoreThemeVersion).where(
                StoreThemeVersion.tenant_id == self.tenant.id, StoreThemeVersion.version == version
            )
        )
        if old is None:
            raise NotFoundError("No such theme version", error_code=ThemeErrorCode.VERSION_NOT_FOUND)
        if not _current_schema(old.document):
            raise ConflictError(
                "This version used a template that has been retired, so it can't be restored",
                error_code=ThemeErrorCode.VERSION_RETIRED,
            )
        document = ThemeDocument.model_validate(old.document)
        await self._allow_template(row, document.template)
        self._set_draft(row, _dump(document), user_id)
        await self.session.commit()
        return await self.read()

    async def start_draft_from_template(self, template: str, user_id: uuid.UUID | None) -> ThemeRead:
        """Editor: replace the draft with a template's preset (nothing goes live yet)."""
        await entitlements.require_feature(self.session, self.tenant.id, Feature.THEME_EDITOR)
        row = await self.ensure()
        await self._allow_template(row, template)
        self._set_draft(row, _dump(ThemeDocument.model_validate(preset(template))), user_id)
        await self.session.commit()
        return await self.read()

    async def apply_template(self, store: Store, template: str, user_id: uuid.UUID | None) -> None:
        """Store settings: switch the live store to a template's preset. The caller commits.

        The caller (StoreService.update) has already checked the plan allows it.
        Choosing the template the store already has changes nothing.
        """
        row = await self.ensure(store, commit=False)
        if row.template == template:
            return
        document = _dump(ThemeDocument.model_validate(preset(template)))
        await self._publish(row, document, "template", user_id)
        # A draft of another template would publish the old choice back.
        if row.draft is not None and row.draft.get("template") != template:
            self._set_draft(row, None, None)

    async def assign_by_operator(self, template: str) -> None:
        """Platform operator: put any registered template live, whatever the plan.

        Publishes the template's preset as a new version (source "operator");
        a draft of another template is dropped, as with apply_template. The
        caller records the platform action and commits.
        """
        if template not in TEMPLATES:
            raise ValueError(f"Unknown template: {template}")
        row = await self.ensure(commit=False)
        document = _dump(ThemeDocument.model_validate(preset(template)))
        # Operators are platform accounts, not brand users: no created_by_user_id.
        await self._publish(row, document, "operator", None)
        if row.draft is not None and row.draft.get("template") != template:
            self._set_draft(row, None, None)

    async def build_privately(self, template: str | None) -> None:
        """Platform team: a new template beside the live one, seen only with the private link. None throws it away. The caller commits."""
        if template is not None and template not in TEMPLATES:
            raise ValueError(f"Unknown template: {template}")
        row = await self.ensure(commit=False)
        row.private_build = _dump(ThemeDocument.model_validate(preset(template))) if template else None

    async def switch_to_build(self) -> str:
        """Platform team: the privately built template goes live. The caller records it and commits."""
        row = await self.ensure(commit=False)
        if row.private_build is None:
            raise ConflictError("No template is being built privately")
        document = row.private_build
        await self._publish(row, document, "operator", None)
        if row.draft is not None and row.draft.get("template") != document["template"]:
            self._set_draft(row, None, None)
        row.private_build = None
        return document["template"]

    # ---------------------------------------------------------------- helpers

    async def _allow_template(self, row: StoreTheme, template: str) -> None:
        if template not in (row.template, CLASSIC):
            from app.charges.purchases import require_level

            await entitlements.require_feature(self.session, self.tenant.id, Feature.THEME_TEMPLATES_ALL)
            await require_level(self.session, self.tenant.id, template)

    async def _publish(self, row: StoreTheme, document: dict[str, Any], source: str, user_id: uuid.UUID | None) -> None:
        latest = await self.session.scalar(
            select(func.max(StoreThemeVersion.version)).where(StoreThemeVersion.tenant_id == self.tenant.id)
        )
        version = (latest or 0) + 1
        now = _now()
        self.session.add(self._version(version, document, source, user_id, now))
        row.template = document["template"]
        row.published = document
        row.published_version = version
        row.published_at = now
        store = await self.session.scalar(select(Store).where(Store.tenant_id == self.tenant.id))
        if store is not None:
            store.theme = row.template
        await self.session.flush()

    def _set_draft(self, row: StoreTheme, document: dict[str, Any] | None, user_id: uuid.UUID | None) -> None:
        row.draft = document
        row.draft_updated_at = _now() if document is not None else None
        row.draft_updated_by_user_id = user_id if document is not None else None

    def _version(
        self, version: int, document: dict[str, Any], source: str, user_id: uuid.UUID | None, now: datetime
    ) -> StoreThemeVersion:
        return StoreThemeVersion(
            tenant_id=self.tenant.id,
            version=version,
            template=document["template"],
            document=document,
            source=source,
            created_by_user_id=user_id,
            created_at=now,
        )
