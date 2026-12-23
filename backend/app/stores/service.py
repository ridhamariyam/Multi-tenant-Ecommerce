"""A brand's storefront configuration, publication and custom domains.

Every method acts on the brand the service was built for; that brand comes
from the resolved tenant, never from the request body.
"""

from __future__ import annotations

import secrets
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import null, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.error_codes import StoreErrorCode
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.stores.constants import CLASSIC_THEME, RESERVED_SUBDOMAINS
from app.stores import dns_check, expiry
from app.stores.dns_check import DnsCheck, RoutingCheck, check_ownership, record_name, record_value
from app.stores.models import Store
from app.stores.schemas import DnsRecordRead, DomainCheckRead, DomainCreate, DomainRead, StoreRead, StoreUpdate
from app.subscriptions.constants import Feature
from app.tenants.models import Tenant, TenantDomain


def store_url(store: Store) -> str:
    settings = get_settings()
    return settings.storefront_url_template.format(
        subdomain=store.subdomain, root=settings.platform_root_domain
    )


# Why a self-signed-up store can't go live yet, by its sign-up's status.
AWAITING_REVIEW_REASONS = {
    "DRAFT": "Finish your store details in Start your store and send them to us. We'll check them and make your store live.",
    "SUBMITTED": "Your store details are with our team for review. We'll make your store live once they're checked.",
    "CHANGES_REQUESTED": "Our team asked for a few changes. Update your details in Start your store and send them again; we'll make your store live after that.",
}


UNPAID_REASON = "Choose a plan and pay in Plan & billing first. Your store stays private until then."


async def publish_blocked(session: AsyncSession, store: Store) -> str | None:
    """Why the owner may not publish, or None.

    A brand that signed up on ecommee.online goes live the first time only
    through the platform team's Make live (onboarding admin_router.make_live).
    A store nothing was paid for stays private until its owner pays. Other brands
    the team set up (no sign-up row) and stores already live once publish and
    unpublish freely.
    """
    if store.published_at is not None:
        return None
    from app.onboarding.models import StoreApplication

    status = await session.scalar(select(StoreApplication.status).where(StoreApplication.tenant_id == store.tenant_id))
    if status and status in AWAITING_REVIEW_REASONS:
        return AWAITING_REVIEW_REASONS[status]
    from app.subscriptions.models import BrandSubscription
    from app.subscriptions.service import never_paid

    sub = await session.scalar(select(BrandSubscription).where(BrandSubscription.tenant_id == store.tenant_id))
    return UNPAID_REASON if never_paid(sub) else None


def store_read(store: Store, *, blocked: str | None = None) -> StoreRead:
    return StoreRead(
        id=store.id,
        name=store.name,
        subdomain=store.subdomain,
        url=store_url(store),
        theme=store.theme,
        logo_url=store.logo_url,
        favicon_url=store.favicon_url,
        primary_color=store.primary_color,
        secondary_color=store.secondary_color,
        published=store.published,
        published_at=store.published_at,
        design_managed=store.design_managed,
        publish_blocked=blocked,
    )


def cname_target(store: Store | None) -> str:
    """What a brand's own (sub)domain should CNAME to."""
    settings = get_settings()
    if settings.platform_cname_target.strip():
        return settings.platform_cname_target.strip().lower().rstrip(".")
    root = settings.platform_root_domain.strip().lower()
    return f"{store.subdomain}.{root}" if store else root


def ingress_ips() -> list[str]:
    return [ip.strip() for ip in get_settings().platform_ingress_ips.split(",") if ip.strip()]


def domain_check_read(
    domain: TenantDomain,
    result: DnsCheck,
    store: Store | None,
    routing: RoutingCheck | None = None,
    certificate: bool = False,
) -> DomainCheckRead:
    live = bool(domain.verified_at and routing and routing.ok and certificate)
    return DomainCheckRead(
        domain=domain_read(domain, store),
        verified=result.verified,
        record_name=result.record_name,
        expected=result.expected,
        found=result.found,
        problem=result.problem,
        routing_ok=bool(routing and routing.ok),
        routing_found=routing.found if routing else [],
        routing_problem=routing.problem if routing else None,
        certificate_ready=certificate,
        live_url=f"https://{domain.domain}" if live else None,
        store_url=store_url(store) if store else "",
    )


def domain_read(domain: TenantDomain, store: Store | None = None) -> DomainRead:
    record = (
        record_value(domain.verification_token)
        if domain.verified_at is None and domain.verification_token
        else None
    )
    records = []
    if record:
        records.append(DnsRecordRead(type="TXT", name=record_name(domain.domain), value=record, purpose="Proves you own the domain"))
    records += [
        DnsRecordRead(type=r.type, name=r.name, value=r.value, purpose=r.purpose)
        for r in dns_check.routing_records(domain.domain, cname_target(store), ingress_ips())
    ]
    return DomainRead(
        id=domain.id,
        domain=domain.domain,
        is_primary=domain.is_primary,
        verified_at=domain.verified_at,
        verification_record=record,
        records=records,
        created_at=domain.created_at,
        expires_at=domain.expires_at if expiry.on() else None,
        expiry_source=domain.expiry_source if expiry.on() else None,
    )


async def check_subdomain_available(
    session: AsyncSession, subdomain: str, *, tenant_id: UUID | None = None
) -> None:
    if subdomain in RESERVED_SUBDOMAINS:
        raise ValidationError(
            "That address is reserved", error_code=StoreErrorCode.SUBDOMAIN_RESERVED
        )
    query = select(Store.id).where(Store.subdomain == subdomain)
    if tenant_id is not None:
        query = query.where(Store.tenant_id != tenant_id)
    if await session.scalar(query) is not None:
        raise ConflictError("That address is taken", error_code=StoreErrorCode.SUBDOMAIN_TAKEN)


class StoreService:
    def __init__(self, session: AsyncSession, tenant: Tenant) -> None:
        self.session = session
        self.tenant = tenant

    async def get(self) -> Store:
        store = await self.session.scalar(select(Store).where(Store.tenant_id == self.tenant.id))
        if store is None:
            raise NotFoundError("This brand has no store yet", error_code=StoreErrorCode.NOT_FOUND)
        return store

    async def update(self, data: StoreUpdate, user_id: UUID | None = None) -> Store:
        from app.themes.service import ThemeService

        store = await self.get()
        changes = data.model_dump(exclude_unset=True)
        theme = changes.pop("theme", None)
        if theme is not None and theme not in (store.theme, CLASSIC_THEME):
            from app.charges.purchases import require_level

            await self._require_feature(Feature.THEME_TEMPLATES_ALL)
            await require_level(self.session, self.tenant.id, theme)
        if "subdomain" in changes and changes["subdomain"] != store.subdomain:
            await check_subdomain_available(
                self.session, changes["subdomain"], tenant_id=self.tenant.id
            )
        for field, value in changes.items():
            setattr(store, field, value)
        if theme is not None:
            # Publishes the template's preset as a new theme version and sets store.theme.
            await ThemeService(self.session, self.tenant).apply_template(store, theme, user_id)
        await self._commit_unique()
        await self.session.refresh(store)
        return store

    async def set_published(self, published: bool) -> Store:
        store = await self.get()
        if published:
            reason = await publish_blocked(self.session, store)
            if reason:
                raise ConflictError(reason, error_code=StoreErrorCode.AWAITING_REVIEW)
        store.published = published
        # published_at keeps the first publication date across unpublishing.
        if published and store.published_at is None:
            store.published_at = datetime.now(timezone.utc)
        if published:
            # A store the team built, opened by its owner: a period already paid starts today.
            from app.lifecycle.service import went_live
            from app.subscriptions.payments import prepaid_payment

            if await prepaid_payment(self.session, store.tenant_id) is not None:
                await went_live(self.session, store.tenant_id)
        await self.session.commit()
        await self.session.refresh(store)
        return store

    async def list_domains(self) -> list[TenantDomain]:
        return list(
            await self.session.scalars(
                select(TenantDomain)
                .where(TenantDomain.tenant_id == self.tenant.id)
                .order_by(TenantDomain.created_at)
            )
        )

    async def _require_feature(self, feature: Feature) -> None:
        from app.subscriptions.service import SubscriptionService

        await SubscriptionService(self.session, self.tenant.id).require_feature(feature)

    async def add_domain(self, data: DomainCreate) -> TenantDomain:
        # Adding needs the plan; a domain the brand already has keeps verifying
        # and serving after a downgrade (check_domain is not gated).
        await self._require_feature(Feature.CUSTOM_DOMAINS)
        root = get_settings().platform_root_domain.lower()
        if data.domain == root or data.domain.endswith(f".{root}"):
            raise ValidationError(
                "Platform addresses are set with the store's subdomain",
                error_code=StoreErrorCode.DOMAIN_INVALID,
            )
        if await self.session.scalar(
            select(TenantDomain.id).where(TenantDomain.domain == data.domain)
        ) is not None:
            raise ConflictError("That domain is already in use", error_code=StoreErrorCode.DOMAIN_TAKEN)

        if data.is_primary:
            for existing in await self.list_domains():
                existing.is_primary = False
            await self.session.flush()
        domain = TenantDomain(
            tenant_id=self.tenant.id,
            domain=data.domain,
            is_primary=data.is_primary,
            # Not served until ownership is proven (see DomainRead.verification_record).
            # null() writes NULL explicitly; None would let the column default fire.
            verified_at=null(),
            verification_token=secrets.token_hex(16),
        )
        self.session.add(domain)
        await self._commit_unique(StoreErrorCode.DOMAIN_TAKEN, "That domain is already in use")
        await self.session.refresh(domain)
        return domain

    async def check_domain(
        self, domain_id: UUID
    ) -> tuple[TenantDomain, DnsCheck, bool, RoutingCheck | None, bool]:
        """One click: ownership (TXT), then routing (CNAME/A), then the HTTPS certificate.

        A TXT match verifies the domain (it then starts serving). Returns the
        domain, the TXT lookup, whether this check verified it, the routing
        lookup (None until verified) and whether HTTPS already works.
        """
        domain = await self.session.scalar(
            select(TenantDomain).where(
                TenantDomain.id == domain_id, TenantDomain.tenant_id == self.tenant.id
            )
        )
        if domain is None:
            raise NotFoundError("Domain not found", error_code=StoreErrorCode.DOMAIN_NOT_FOUND)
        newly = False
        if domain.verified_at is not None:
            result = DnsCheck(True, record_name(domain.domain), "", [])
        else:
            result = await check_ownership(domain.domain, domain.verification_token)
            if result.verified:
                domain.verified_at = datetime.now(timezone.utc)
                await self.session.commit()
                await self.session.refresh(domain)
                newly = True
        routing, certificate = None, False
        if domain.verified_at is not None:
            store = await self.session.scalar(select(Store).where(Store.tenant_id == self.tenant.id))
            routing = await dns_check.check_routing(domain.domain, cname_target(store), ingress_ips())
            if routing.ok:
                certificate = await dns_check.certificate_ready(domain.domain)
        return domain, result, newly, routing, certificate

    async def remove_domain(self, domain_id: UUID) -> None:
        domain = await self.session.scalar(
            select(TenantDomain).where(
                TenantDomain.id == domain_id, TenantDomain.tenant_id == self.tenant.id
            )
        )
        if domain is None:
            raise NotFoundError("Domain not found", error_code=StoreErrorCode.DOMAIN_NOT_FOUND)
        await self.session.delete(domain)
        await self.session.commit()

    async def _commit_unique(
        self,
        code: StoreErrorCode = StoreErrorCode.SUBDOMAIN_TAKEN,
        message: str = "That address is taken",
    ) -> None:
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictError(message, error_code=code) from exc
