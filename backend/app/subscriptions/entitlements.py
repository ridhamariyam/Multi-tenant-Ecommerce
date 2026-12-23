"""What a brand's plan lets it do, checked on the server for every gated call.

    await require_feature(session, tenant_id, Feature.SHIPROCKET)
    await check_limit(session, tenant_id, Limit.PRODUCTS)

Errors carry stable codes and a details entry the console turns into an
upgrade card:

- FEATURE_NOT_IN_PLAN: {"reason": "feature_not_in_plan", "feature", "plan",
  "upgrade_plan", "upgrade_plan_name", "upgrade_monthly_price"}
- PLAN_LIMIT_REACHED: {"reason": "plan_limit_reached", "limit", "max",
  "current", "plan", "upgrade_plan", ...}

`upgrade_plan` is the cheapest public plan that would allow it (None if none does).

A brand with no subscription row (tenants that predate plans, and the test
suite's legacy tenants) is unrestricted. A brand on trial has the trial
plan's limits and features, but no messages and no AI images.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.constants import STAFF_ROLES, UserStatus
from app.auth.dependencies import CurrentUser
from app.core.database import get_db
from app.core.error_codes import BillingErrorCode
from app.core.exceptions import PermissionDeniedError
from app.subscriptions.constants import (
    CUSTOM_PLAN,
    DEFAULT_TRIAL_DAYS,
    FEATURE_LABELS,
    LIMIT_COLUMNS,
    LIMIT_LABELS,
    NEVER_FEATURES,
    PRO_ONLY_FEATURES,
    SOFT_LIMITS,
    UPGRADE_PLAN_CODES,
    Feature,
    Limit,
    SubscriptionStatus,
)
from app.subscriptions.models import BrandSubscription, CustomPlanTerms, PlatformSettings, SubscriptionPlan
from app.tenants.resolver import CurrentTenant

METERED = (Limit.MESSAGES, Limit.AI_IMAGES)


@dataclass(frozen=True)
class Entitlements:
    plan_code: str | None
    plan_name: str | None
    status: str | None
    billing_period: str
    features: frozenset[str] = field(default_factory=frozenset)
    limits: dict[str, int | None] = field(default_factory=dict)
    monthly_price: int = 0
    yearly_price: int = 0
    setup_fee: int = 0
    unrestricted: bool = False
    # The platform's demo store: no billing, no limits, never paused.
    exempt: bool = False
    # On Basic terms: the plan (or Custom quote) itself has none of Pro's tools.
    # Per-store overrides don't count: a Basic store the team gave a Pro tool is still Basic.
    basic_terms: bool = False

    @property
    def trialing(self) -> bool:
        return self.status == SubscriptionStatus.TRIALING.value

    def has(self, feature: Feature | str) -> bool:
        return self.unrestricted or str(getattr(feature, "value", feature)) in self.features

    def limit(self, limit: Limit) -> int | None:
        """The cap (None = unlimited)."""
        return None if self.unrestricted else self.limits.get(limit.value)

    def price(self, billing_period: str) -> int:
        return self.yearly_price if billing_period == "yearly" else self.monthly_price


UNRESTRICTED = Entitlements(plan_code=None, plan_name=None, status=None, billing_period="monthly", unrestricted=True)


async def platform_settings(session: AsyncSession) -> PlatformSettings:
    """The single settings row (created with defaults when missing, e.g. in tests)."""
    row = await session.get(PlatformSettings, 1)
    if row is None:
        row = PlatformSettings(id=1, trial_days=DEFAULT_TRIAL_DAYS, plan_tax_percent=Decimal("0.00"))
        session.add(row)
        await session.flush()
    return row


def terms_source(plan: SubscriptionPlan, custom: CustomPlanTerms | None):
    """Where prices, limits and features come from: the Custom quote, else the plan."""
    return custom if plan.code == CUSTOM_PLAN and custom is not None else plan


def plan_features(source, overrides: dict | None = None) -> frozenset[str]:
    """The features a store has: its plan's (or Custom terms'), then its own overrides.

    Features never offered, or not included right now, stay off whatever is stored.
    """
    on = {k for k, v in (source.features or {}).items() if v}
    for key, value in (overrides or {}).items():
        (on.add if value else on.discard)(key)
    from app.core import flags

    # Never offered: off everywhere. Not included right now: off while their
    # platform flag is off (always in production; the test suite turns flags on).
    return frozenset(on - {f.value for f in NEVER_FEATURES} - flags.disabled_features())


def _entitlements(sub: BrandSubscription, plan: SubscriptionPlan, custom: CustomPlanTerms | None) -> Entitlements:
    source = terms_source(plan, custom)
    limits: dict[str, int | None] = {limit.value: getattr(source, column, None) for limit, column in LIMIT_COLUMNS.items()}
    for key, value in (getattr(sub, "limit_overrides", None) or {}).items():
        # The team's per-store limit (e.g. 100 products for one client) replaces the plan's.
        if key in limits and isinstance(value, int) and value >= 0:
            limits[key] = value
    if sub.status == SubscriptionStatus.TRIALING.value:
        # A trial gets no messages and no AI images, whatever the plan.
        for limit in METERED:
            limits[limit.value] = 0
    if getattr(sub, "billing_exempt", False):
        # The demo store: no plan limits at all (features still follow the plan).
        limits = {key: None for key in limits}
    return Entitlements(
        plan_code=plan.code,
        plan_name=plan.name,
        status=sub.status,
        billing_period=sub.billing_period,
        features=plan_features(source, getattr(sub, "feature_overrides", None)),
        limits=limits,
        monthly_price=source.monthly_price,
        yearly_price=source.yearly_price,
        setup_fee=source.setup_fee,
        exempt=bool(getattr(sub, "billing_exempt", False)),
        basic_terms=not any(f.value in plan_features(source) for f in PRO_ONLY_FEATURES),
    )


async def get_entitlements(session: AsyncSession, tenant_id: uuid.UUID) -> Entitlements:
    row = (
        await session.execute(
            select(BrandSubscription, SubscriptionPlan)
            .join(SubscriptionPlan, SubscriptionPlan.id == BrandSubscription.plan_id)
            .where(BrandSubscription.tenant_id == tenant_id)
        )
    ).one_or_none()
    if row is None:
        return UNRESTRICTED
    sub, plan = row
    custom = None
    if plan.code == CUSTOM_PLAN:
        custom = await session.scalar(select(CustomPlanTerms).where(CustomPlanTerms.tenant_id == tenant_id))
    return _with_addons(_entitlements(sub, plan, custom), await _addons(session, tenant_id))


async def _addons(session: AsyncSession, tenant_id: uuid.UUID) -> dict[str, int]:
    """The add-ons this store can use now, and how many of each."""
    from app.charges.models import ACTIVE, StoreAddon
    from app.subscriptions.extras import running

    rows = (await session.scalars(select(StoreAddon).where(StoreAddon.tenant_id == tenant_id, StoreAddon.status == ACTIVE))).all()
    return {a.key: a.quantity for a in rows if running(a)}


def _with_addons(ent: Entitlements, addons: dict[str, int]) -> Entitlements:
    """What the add-ons let a store do. basic_terms is untouched: a Basic store with an extra is still on Basic."""
    from app.core import flags
    from app.subscriptions.extras import EXTRAS, STAFF_LOGIN

    if not addons:
        return ent
    gives = {"own_domain": Feature.CUSTOM_DOMAINS, **{k: e.feature for k, e in EXTRAS.items()}}
    extra = {gives[key].value for key in addons if gives.get(key)} - flags.disabled_features()
    limits, staff = dict(ent.limits), Limit.STAFF.value
    if limits.get(staff) is not None:
        limits[staff] += addons.get(STAFF_LOGIN, 0)
    return replace(ent, features=ent.features | extra, limits=limits)


def _require_not_parked(feature: Feature) -> None:
    """A parked platform feature (app.core.flags) is off for every plan: FEATURE_DISABLED."""
    from app.core import flags

    for flag, parked in flags.PARKED_FEATURES.items():
        if feature.value in parked:
            flags.require_enabled(flag)


async def has_feature(session: AsyncSession, tenant_id: uuid.UUID, feature: Feature) -> bool:
    """For background jobs: whether this brand's plan includes `feature` right now
    (always False for a parked platform feature while its flag is off)."""
    from app.core import flags

    if Feature(feature).value in flags.disabled_features():
        return False
    return (await get_entitlements(session, tenant_id)).has(feature)


def current_period_key(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


async def usage(session: AsyncSession, tenant_id: uuid.UUID) -> dict[str, int]:
    """Current use of every limit (messages/AI images: this calendar month)."""
    from app.catalogue.constants import CatalogueStatus
    from app.catalogue.models import Product, ProductImage
    from app.users.models import User

    async def count(model, *where) -> int:
        return int(await session.scalar(select(func.count()).select_from(model).where(model.tenant_id == tenant_id, *where)) or 0)

    from app.subscriptions.metering import used_this_period
    from app.subscriptions.order_limit import orders_this_month

    metered = await used_this_period(session, tenant_id)
    photos = (
        select(func.count().label("n"))
        .select_from(ProductImage)
        .where(ProductImage.tenant_id == tenant_id)
        .group_by(ProductImage.product_id)
        .subquery("photos")
    )
    return {
        Limit.PRODUCTS.value: await count(Product, Product.status != CatalogueStatus.ARCHIVED.value),
        Limit.STAFF.value: await count(User, User.role.in_(STAFF_ROLES), User.status == UserStatus.ACTIVE.value),
        Limit.MESSAGES.value: metered.get("message", 0),
        Limit.AI_IMAGES.value: metered.get("ai_image", 0),
        Limit.ORDERS.value: await orders_this_month(session, tenant_id),
        # Per product: the most photos any one product has.
        Limit.PHOTOS.value: int(await session.scalar(select(func.coalesce(func.max(photos.c.n), 0))) or 0),
    }


async def public_plans(session: AsyncSession) -> list[SubscriptionPlan]:
    from app.subscriptions.service import ensure_default_plans

    await ensure_default_plans(session)  # a no-op once the migration has seeded them
    return list(
        (
            await session.scalars(
                select(SubscriptionPlan)
                .where(SubscriptionPlan.is_active.is_(True), SubscriptionPlan.is_public.is_(True))
                .order_by(SubscriptionPlan.monthly_price, SubscriptionPlan.sort_order)
            )
        ).all()
    )


async def upgrade_plans(session: AsyncSession) -> list[SubscriptionPlan]:
    """Basic and Pro (active), cheapest first: the plans a client can be on without a quote."""
    from app.subscriptions.service import ensure_default_plans

    await ensure_default_plans(session)
    return list(
        (
            await session.scalars(
                select(SubscriptionPlan)
                .where(SubscriptionPlan.is_active.is_(True), SubscriptionPlan.code.in_(UPGRADE_PLAN_CODES))
                .order_by(SubscriptionPlan.monthly_price, SubscriptionPlan.sort_order)
            )
        ).all()
    )


async def cheapest_plan_for(
    session: AsyncSession, *, feature: Feature | None = None, limit: Limit | None = None, needed: int = 0
) -> SubscriptionPlan | None:
    """The cheapest plan a store can move to (Basic or Pro) that has `feature`, or allows `needed` of `limit`.

    Pro counts even while it is not on the public price list: the console then
    says "Available on Pro" and points to WhatsApp support instead of checkout.
    """
    for plan in await upgrade_plans(session):
        if feature is not None and not (plan.features or {}).get(feature.value):
            continue
        if limit is not None:
            cap = getattr(plan, LIMIT_COLUMNS[limit])
            if cap is not None and cap < needed:
                continue
        return plan
    return None


def _upgrade(plan: SubscriptionPlan | None) -> dict:
    return {
        "upgrade_plan": plan.code if plan else None,
        "upgrade_plan_name": plan.name if plan else None,
        "upgrade_monthly_price": plan.monthly_price if plan else None,
    }


async def require_feature(session: AsyncSession, tenant_id: uuid.UUID, feature: Feature | str) -> Entitlements:
    feature = Feature(feature)
    _require_not_parked(feature)
    ent = await get_entitlements(session, tenant_id)
    if ent.has(feature):
        return ent
    target = await cheapest_plan_for(session, feature=feature)
    label = FEATURE_LABELS.get(feature.value, feature.value)
    suffix = f" Upgrade to {target.name} to use it." if target else " Contact us to add it."
    raise PermissionDeniedError(
        f"{label} is not included in your {ent.plan_name} plan.{suffix}",
        error_code=BillingErrorCode.FEATURE_NOT_IN_PLAN,
        details=[{"reason": "feature_not_in_plan", "feature": feature.value, "plan": ent.plan_code, **_upgrade(target)}],
    )


async def check_limit(
    session: AsyncSession, tenant_id: uuid.UUID, limit: Limit, *, current: int | None = None, adding: int = 1
) -> Entitlements:
    """Refuse when `current + adding` would go over the plan's cap for `limit`.

    Soft limits (orders a month) are never checked here: going over them refuses nothing.
    """
    if limit in SOFT_LIMITS:
        raise ValueError(f"{limit.value} is a soft limit and is never enforced")
    ent = await get_entitlements(session, tenant_id)
    cap = ent.limit(limit)
    if cap is None:
        return ent
    if current is None:
        current = (await usage(session, tenant_id))[limit.value]
    if current + adding <= cap:
        return ent
    target = await cheapest_plan_for(session, limit=limit, needed=current + adding)
    label = LIMIT_LABELS[limit.value]
    suffix = f" Upgrade to {target.name} for more." if target else ""
    raise PermissionDeniedError(
        (f"Your {ent.plan_name} plan allows {cap} {label}.{suffix}" if limit == Limit.PHOTOS
         else f"Your {ent.plan_name} plan allows {cap} {label}; you have {current}.{suffix}"),
        error_code=BillingErrorCode.PLAN_LIMIT_REACHED,
        details=[{
            "reason": "plan_limit_reached", "limit": limit.value, "max": cap, "current": current,
            "plan": ent.plan_code, **_upgrade(target),
        }],
    )  # fmt: skip


def feature_required(feature: Feature):
    """A route dependency: the signed-in user's brand must have `feature`.

    Authentication runs first (CurrentUser), so an anonymous caller gets 401,
    never a hint about the brand's plan.
    """

    async def gate(tenant: CurrentTenant, user: CurrentUser, session: AsyncSession = Depends(get_db)) -> None:
        await require_feature(session, tenant.id, feature)

    gate.__name__ = f"requires_{feature.value}"
    return Depends(gate)


async def is_basic(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """Whether the brand is on Basic terms: a known plan with none of Pro's tools.

    True for the BASIC plan and for Custom quotes built on Basic, also when the
    team switched a Pro tool on for the store: the store keeps the
    simple console and the Basic billing page. A brand with no plan
    (unrestricted) is not Basic.
    """
    ent = await get_entitlements(session, tenant_id)
    return not ent.unrestricted and ent.plan_code is not None and ent.basic_terms


async def gst_allowed(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    """GST is for Pro and Custom; a Basic store may add it as its one extra."""
    if not await is_basic(session, tenant_id):
        return True
    from app.core.flags import PlatformFlag, enabled
    from app.subscriptions import extras

    if not (enabled(PlatformFlag.GST_INVOICES) and enabled(PlatformFlag.PAID_EXTRAS)):
        return False
    row = (await extras.rows(session, tenant_id)).get(extras.GST_INVOICES)
    return row is not None and extras.running(row)
