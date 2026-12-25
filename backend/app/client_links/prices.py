"""What a client pays today and after that, worked out only here: never taken from a browser."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.client_links.models import CustomRequest, PriceItem
from app.core.exceptions import NotFoundError, ValidationError

PLANS = ("BASIC", "PRO")
DEFAULT = "default"
# A template level is paid once, on either plan. Clients choose a level, never a template by name.
LEVELS = {
    "default": ("Default", "Our standard design in your logo and colours."),
    "classic": ("Classic", "A different layout from our collection, set up for your shop."),
    "premium": ("Premium", "A richer layout with more sections, banners and photos."),
    "pro": ("Pro template", "Our most detailed designs, with moving parts."),
}
# Which designs belong to which level (only the team and the store's own template list see design names).
DESIGNS = {"default": ("classic",), "classic": ("pulse", "gallery", "rive"), "premium": ("sol", "loom"), "pro": ("swell",)}


def level_of(template: str) -> str:
    return next(level for level, designs in DESIGNS.items() if template in designs)


# First prices (paise); the team changes them in Super admin.
FIRST_PRICES = {
    "level:classic": 50000, "level:premium": 70000, "level:pro": 100000,
    "domain:BASIC": 49900, "domain:PRO": 0,
    "extra:monthly": 24900, "extra:yearly": 249900,
    "whatsapp:offer": 120, "whatsapp:order": 20,  # each message, once the included ones are used
    # Custom work: the build once ("from" for Large), then with a Basic or Pro plan, or software on its own.
    "custom:small_build": 399900, "custom:small_plan_monthly": 29900, "custom:small_plan_yearly": 329900,
    "custom:small_software_monthly": 59900, "custom:small_software_yearly": 659900,
    "custom:medium_build": 999900, "custom:medium_plan_monthly": 59900, "custom:medium_plan_yearly": 659900,
    "custom:medium_software_monthly": 99900, "custom:medium_software_yearly": 1099900,
    "custom:large_build": 2499900, "custom:large_plan_monthly": 99900, "custom:large_plan_yearly": 1099900,
    "custom:large_software_monthly": 199900, "custom:large_software_yearly": 2199900,
}  # fmt: skip


# What Custom means, in the website's words. A client's own list is written in their quote.
CUSTOM_INCLUDED = [
    "Anything we have to build: a page, a tool, or a whole system",
    "Beside a Basic or Pro store, or as software on its own",
    "Their own design and concept",
    "What is included and the price are written down before they pay",
    "Setup time agreed per project, 2 free rounds of changes",
]

CUSTOM_PARTS = {
    "build": "build, once", "plan_monthly": "a month with a plan", "plan_yearly": "a year with a plan",
    "software_monthly": "a month, software only", "software_yearly": "a year, software only",
}  # fmt: skip


def item_name(key: str) -> str:
    kind, _, name = key.partition(":")
    if kind == "level":
        return f"{LEVELS[name][0]} template" if name != "pro" else LEVELS[name][0]
    if kind == "custom":
        size, _, part = name.partition("_")
        return f"Custom, {size}: {CUSTOM_PARTS[part]}"
    if kind == "whatsapp":
        return "WhatsApp offer message, each" if name == "offer" else "WhatsApp order message, each"
    if kind == "extra":
        return "Each extra, a year" if name == "yearly" else "Each extra, a month"
    return f"Connect own domain ({'Pro' if name == 'PRO' else 'Basic'})"


@dataclass(frozen=True)
class Line:
    label: str
    amount: int


@dataclass
class ClientQuote:
    plan_code: str
    plan_name: str
    billing_period: str
    level: str
    own_domain: bool
    lines: list[Line] = field(default_factory=list)
    tax: int = 0
    total: int = 0
    then: int = 0  # every period after the first
    due_before_live: int = 0  # Custom: the rest of the build price
    currency: str = "INR"
    # The parts of the total, before tax.
    setup: int = 0
    first: int = 0
    level_price: int = 0
    domain_price: int = 0
    extras: dict[str, int] = field(default_factory=dict)
    extras_price: int = 0  # each period


async def items(session: AsyncSession) -> dict[str, PriceItem]:
    """The price list. A missing price is added; one that exists is never changed."""
    await session.execute(
        insert(PriceItem)
        .values([{"id": uuid.uuid4(), "key": key, "amount": amount} for key, amount in FIRST_PRICES.items()])
        .on_conflict_do_nothing(constraint="uq_price_items_key")
    )
    return {i.key: i for i in (await session.scalars(select(PriceItem))).all()}


async def levels(session: AsyncSession) -> list[tuple[str, int]]:
    rows = await items(session)
    return [(key, 0 if key == DEFAULT else rows[f"level:{key}"].amount) for key in LEVELS]


def _custom_sizes(rows: dict[str, int]) -> list[dict]:
    """Small, Medium and Large with their prices; none while Custom prices are switched off."""
    from app.core.flags import PlatformFlag, enabled

    if not enabled(PlatformFlag.CUSTOM_PRICES):
        return []
    return [
        {"key": size, "name": size.title(), "starts_from": size == "large", **{part: rows[f"custom:{size}_{part}"] for part in CUSTOM_PARTS}}
        for size in ("small", "medium", "large")
    ]


async def custom_sizes(session: AsyncSession) -> list[dict]:
    return _custom_sizes({key: row.amount for key, row in (await items(session)).items()})


async def on_the_site(session: AsyncSession) -> dict:
    """What the website may show: each part only once its switch is on, so nothing is advertised before it can be bought."""
    from app.core.flags import PlatformFlag, enabled, launching_soon

    rows = {key: row.amount for key, row in (await items(session)).items()}
    out: dict = {"custom": _custom_sizes(rows), "addons": [], "soon": [key.removesuffix("_soon") for key, shown in launching_soon().items() if shown]}
    if enabled(PlatformFlag.PAID_EXTRAS):
        out["addons"] = [
            {"key": key, "name": LEVELS[key][0], "text": LEVELS[key][1], "once": rows[f"level:{key}"]} for key in LEVELS if key != DEFAULT
        ] + [
            {"key": "domain", "name": "Your own domain on Basic", "text": "Free on Pro. You buy the domain itself, on both plans.", "once": rows["domain:BASIC"]},
            {"key": "extra", "name": "An extra", "text": "A Pro tool added to your plan. Basic can have one, Pro any number.", "monthly": rows["extra:monthly"], "yearly": rows["extra:yearly"]},
        ]
    return out


async def quote(
    session: AsyncSession, *, plan_code: str, billing_period: str, level: str = DEFAULT, own_domain: bool = False, custom: CustomRequest | None = None,
    extras: dict[str, int] | None = None,
) -> ClientQuote:
    """The total from the server's prices, or from the quote the team set for a Custom store."""
    from app.subscriptions import extras as catalogue
    from app.subscriptions.service import with_plan_tax

    if billing_period not in ("monthly", "yearly"):
        raise ValidationError("Choose monthly or yearly.")
    yearly = billing_period == "yearly"
    out = ClientQuote(plan_code, "Custom", billing_period, level, own_domain)
    if custom is not None:
        out.plan_code = "CUSTOM"
        price = custom.yearly_price if yearly else custom.monthly_price
        if not price or custom.setup_price is None:
            raise ValidationError(f"The quote has no {billing_period} price.", details=[{"field": "billing_period", "message": "Not in the quote"}])
        out.level, out.setup, out.first = DEFAULT, custom.upfront_price, price
        out.due_before_live = custom.setup_price - custom.upfront_price
        if extras:
            raise ValidationError("Extras for a Custom store are part of its quote.")
        out.lines.append(Line("Your build, paid now" if out.due_before_live else "Your build, one time", out.setup))
    else:
        from app.subscriptions.entitlements import public_plans

        plan = next((p for p in await public_plans(session) if p.code == plan_code and p.code in PLANS), None)
        if plan is None:
            raise ValidationError("Choose Basic or Pro.", details=[{"field": "plan_code", "message": "Not on sale"}])
        if level not in LEVELS:
            raise ValidationError("Choose one of the template levels.", details=[{"field": "level", "message": "Unknown level"}])
        rows = await items(session)
        out.plan_name, out.setup, out.first = plan.name, plan.setup_fee, plan.yearly_price if yearly else plan.monthly_price
        out.level_price = 0 if level == DEFAULT else rows[f"level:{level}"].amount
        out.domain_price = rows[f"domain:{plan.code}"].amount if own_domain else 0
        out.lines.append(Line("One-time setup", out.setup))
    out.lines.append(Line(f"First {'year' if yearly else 'month'} of {out.plan_name}", out.first))
    if extras:
        out.extras = catalogue.check(plan_code, extras)
        each = rows[f"extra:{billing_period}"].amount
        for key, number in out.extras.items():
            name = catalogue.EXTRAS[key].name + (f" x {number}" if number > 1 else "")
            out.lines.append(Line(f"{name}, first {'year' if yearly else 'month'}", each * number))
        out.extras_price = each * sum(out.extras.values())
    if out.level != DEFAULT:
        out.lines.append(Line(item_name(f"level:{level}"), out.level_price))
    if own_domain:
        out.lines.append(Line("Connect your own domain", out.domain_price))
    out.tax, out.total = await with_plan_tax(session, sum(line.amount for line in out.lines))
    _, out.then = await with_plan_tax(session, out.first + out.extras_price)
    return out


async def set_price(session: AsyncSession, key: str, amount: int, actor: str) -> tuple[PriceItem, dict]:
    await items(session)
    row = await session.scalar(select(PriceItem).where(PriceItem.key == key).with_for_update())
    if row is None:
        raise NotFoundError("There is no such price")
    changes = {"amount": {"from": row.amount, "to": amount}} if row.amount != amount else {}
    row.amount, row.updated_by = amount, actor
    return row, changes
