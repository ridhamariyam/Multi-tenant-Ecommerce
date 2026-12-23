"""Partner earnings: created only from verified plan payments, recorded in the ledger, reversed by new rows.

Called from app.subscriptions.payments (record_payment, record_refund) inside
the caller's transaction, so a payment and the earnings it creates commit
together or not at all. Every function here is a no-op while FEATURE_PARTNERS
is off.

The example (Basic): A invited B, B invited C, C brought a customer who paid
Rs 1,199 (Rs 500 setup + Rs 699 first month). C earns Rs 150 for that month and
for each later paid month up to 12 in all; B earns Rs 100 once; A earns Rs 50
once. Nothing goes further up, and nothing is given to someone else when a
level is missing.

Not decided yet, so never paid automatically (an alert is raised instead):
yearly payments, payments on another plan than the one acquired (upgrades,
downgrades), payments after the contract ended (reactivation), and partial
refunds.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import flags
from app.partners.constants import REFERRAL_REWARD_L1, REFERRAL_REWARD_L2, REVERSAL, SALES_COMMISSION
from app.partners.models import CommissionContract, CommissionRule, CustomerAttribution, LedgerEntry, Partner, PartnerAlert

logger = logging.getLogger(__name__)

UNPAID_STATUSES = ("pending", "approved", "available")  # reversing these just cancels them
PAID_STATUSES = ("processing", "paid")  # reversing these takes the money back from the next payout


def program_on() -> bool:
    return flags.enabled(flags.PlatformFlag.PARTNERS)


async def alert(
    session: AsyncSession, kind: str, message: str, *, key: str, partner_id: uuid.UUID | None = None, tenant_id: uuid.UUID | None = None
) -> None:
    """Raise an alert for the team once per key (a repeat is ignored)."""
    await session.execute(
        insert(PartnerAlert)
        .values(id=uuid.uuid4(), kind=kind, message=message[:500], dedupe_key=key[:160], partner_id=partner_id, tenant_id=tenant_id)
        .on_conflict_do_nothing(constraint="uq_partner_alerts_dedupe_key")
    )


async def rule_for(session: AsyncSession, plan_code: str, at: datetime) -> CommissionRule | None:
    """The newest version of the plan's rule in force at `at`."""
    return await session.scalar(
        select(CommissionRule)
        .where(CommissionRule.plan_code == plan_code, CommissionRule.effective_from <= at)
        .order_by(CommissionRule.effective_from.desc(), CommissionRule.version.desc())
        .limit(1)
    )


async def _add(session: AsyncSession, entry: LedgerEntry) -> bool:
    """Insert a ledger row unless its idempotency key exists. True if it was added."""
    values = {c.key: getattr(entry, c.key) for c in LedgerEntry.__table__.columns if getattr(entry, c.key, None) is not None}
    values.setdefault("id", uuid.uuid4())
    added = await session.execute(
        insert(LedgerEntry).values(**values).on_conflict_do_nothing(constraint="uq_partner_ledger_idempotency_key").returning(LedgerEntry.id)
    )
    return added.scalar_one_or_none() is not None


async def _start_contract(session: AsyncSession, attribution: CustomerAttribution, payment) -> CommissionContract | None:
    """Confirm the attribution and freeze the terms; the one-time rewards are created here."""
    partner = await session.get(Partner, attribution.partner_id)
    attribution.status, attribution.confirmed_at = "confirmed", payment.paid_at
    rule = await rule_for(session, payment.plan_code, payment.paid_at)
    if rule is None or not rule.enabled or rule.monthly_commission is None:
        await alert(
            session, "rule_missing", f"No commission is configured for {payment.plan_code}: nothing was earned for this customer.",
            key=f"rule_missing:{attribution.tenant_id}", partner_id=attribution.partner_id, tenant_id=attribution.tenant_id,
        )  # fmt: skip
        return None
    level1 = await session.get(Partner, partner.parent_id) if partner and partner.parent_id else None
    level2 = await session.get(Partner, level1.parent_id) if level1 and level1.parent_id else None
    contract = CommissionContract(
        id=uuid.uuid4(), tenant_id=attribution.tenant_id, attribution_id=attribution.id, partner_id=attribution.partner_id,
        rule_id=rule.id, plan_code=payment.plan_code, monthly_commission=rule.monthly_commission,
        commission_months=rule.commission_months, hold_days=rule.hold_days, started_at=payment.paid_at,
        level1_partner_id=level1.id if level1 else None, level1_reward=(rule.level1_reward or 0) if level1 else 0,
        level2_partner_id=level2.id if level2 else None, level2_reward=(rule.level2_reward or 0) if level2 else 0,
    )  # fmt: skip
    session.add(contract)
    await session.flush()
    hold = payment.paid_at + timedelta(days=rule.hold_days)
    for kind, upstream, amount in ((REFERRAL_REWARD_L1, level1, contract.level1_reward), (REFERRAL_REWARD_L2, level2, contract.level2_reward)):
        if upstream is None or amount <= 0:
            continue  # no partner at that level, or no amount: nothing, and nobody else gets it
        if upstream.status != "active":
            await alert(session, "upstream_inactive", f"{upstream.name} is {upstream.status}: their one-time reward was not created.",
                        key=f"upstream_inactive:{contract.id}:{kind}", partner_id=upstream.id, tenant_id=contract.tenant_id)  # fmt: skip
            continue
        await _add(session, LedgerEntry(
            partner_id=upstream.id, contract_id=contract.id, tenant_id=contract.tenant_id, kind=kind, amount=amount,
            status="pending", plan_payment_id=payment.id, hold_until=hold, idempotency_key=f"{kind}:{contract.id}",
        ))  # fmt: skip
    return contract


async def _lapsed_before(session: AsyncSession, payment) -> bool:
    """Whether the customer's previous paid period ran out (past the grace days) before this payment."""
    from app.subscriptions.constants import PAST_DUE_GRACE_DAYS
    from app.subscriptions.models import PlanPayment

    previous_end = await session.scalar(
        select(func.max(PlanPayment.period_end)).where(
            PlanPayment.tenant_id == payment.tenant_id, PlanPayment.kind == "plan", PlanPayment.id != payment.id,
            PlanPayment.paid_at <= payment.paid_at,
        )
    )
    if previous_end is None:
        return False
    return payment.paid_at > previous_end + timedelta(days=PAST_DUE_GRACE_DAYS)


async def _on_hold(session: AsyncSession, tenant_id: uuid.UUID) -> bool:
    from app.lifecycle.models import StoreSetup

    return bool(await session.scalar(select(StoreSetup.commission_on_hold).where(StoreSetup.tenant_id == tenant_id)))


async def on_plan_payment(session: AsyncSession, payment) -> None:
    """A verified plan payment was recorded: confirm the attribution and create what it earns."""
    if not program_on() or payment.kind != "plan" or payment.subscription_amount <= 0:
        return
    attribution = await session.scalar(
        select(CustomerAttribution).where(CustomerAttribution.tenant_id == payment.tenant_id).with_for_update()
    )
    if attribution is None or attribution.status == "void":
        return
    if await _on_hold(session, payment.tenant_id):
        # "Commission to be decided": the partner stays on record, and the attribution stays pending with no contract.
        return
    contract = await session.scalar(
        select(CommissionContract).where(CommissionContract.tenant_id == payment.tenant_id).with_for_update()
    )
    if attribution.status == "pending":
        contract = await _start_contract(session, attribution, payment)
    if contract is None:
        return
    partner = await session.get(Partner, contract.partner_id)

    def skip(kind: str, message: str):
        return alert(session, kind, message, key=f"{kind}:{payment.id}", partner_id=contract.partner_id, tenant_id=contract.tenant_id)

    if contract.ended_at is None and await _lapsed_before(session, payment):
        # The customer cancelled or stopped paying, and came back: the contract ended with the old plan.
        contract.ended_at, contract.end_reason = payment.paid_at, "customer's plan lapsed (cancelled or unpaid)"
    if contract.ended_at is not None:
        return await skip("after_contract_end", f"A payment came after this customer's commission ended ({contract.end_reason}). Reactivation is not decided: nothing earned.")
    if payment.billing_period != "monthly":
        return await skip("yearly_payment", "A yearly payment: commission on yearly plans is not decided, so nothing was earned.")
    if payment.plan_code != contract.plan_code:
        return await skip("plan_changed", f"Paid for {payment.plan_code}, acquired on {contract.plan_code}: upgrades and downgrades are not decided, so nothing was earned.")
    if partner is None or partner.status != "active":
        return await skip("partner_inactive", "The acquiring partner is not active: no commission was created.")
    done = await session.scalar(
        select(func.coalesce(func.max(LedgerEntry.period_number), 0)).where(
            LedgerEntry.contract_id == contract.id, LedgerEntry.kind == SALES_COMMISSION
        )
    )
    period = int(done or 0) + 1
    if period > contract.commission_months:
        contract.ended_at, contract.end_reason = payment.paid_at, f"{contract.commission_months} paid months reached"
        return
    await _add(session, LedgerEntry(
        partner_id=contract.partner_id, contract_id=contract.id, tenant_id=contract.tenant_id, kind=SALES_COMMISSION,
        amount=contract.monthly_commission, status="pending", period_number=period, plan_payment_id=payment.id,
        hold_until=payment.paid_at + timedelta(days=contract.hold_days),
        idempotency_key=f"{SALES_COMMISSION}:{contract.id}:{payment.id}",
    ))  # fmt: skip
    if period == contract.commission_months:
        contract.ended_at, contract.end_reason = payment.paid_at, f"{contract.commission_months} paid months reached"


async def reverse(session: AsyncSession, entry: LedgerEntry, *, reason: str, actor: str) -> LedgerEntry | None:
    """Undo one earning with a new row. Unpaid: both rows cancel out. Paid: the reversal is taken from the next payout."""
    if entry.kind == REVERSAL or entry.status in ("reversed", "rejected"):
        return None
    now = datetime.now(timezone.utc)
    paid = entry.status in PAID_STATUSES
    row = LedgerEntry(
        partner_id=entry.partner_id, contract_id=entry.contract_id, tenant_id=entry.tenant_id, kind=REVERSAL,
        amount=-entry.amount, status="available" if paid else "reversed", reverses_id=entry.id,
        plan_payment_id=entry.plan_payment_id, idempotency_key=f"{REVERSAL}:{entry.id}", note=reason[:500],
        status_changed_at=now, status_changed_by=actor,
    )  # fmt: skip
    if not await _add(session, row):
        return None
    if not paid:
        entry.status, entry.status_changed_at, entry.status_changed_by = "reversed", now, actor
    entry.note = (f"Reversed: {reason}")[:500]
    return row


async def on_refund(session: AsyncSession, payment, refunded_total: int, actor: str) -> None:
    """A refund was recorded on a plan payment. A full refund reverses what that payment earned.

    The commission refund policy (what stays payable after a partial refund) is
    not approved yet, so a partial refund only raises an alert for the team.
    """
    if not program_on():
        return
    entries = (await session.scalars(select(LedgerEntry).where(LedgerEntry.plan_payment_id == payment.id, LedgerEntry.kind != REVERSAL))).all()
    if not entries:
        return
    if refunded_total < payment.subscription_amount:
        await alert(session, "partial_refund", "A partial refund on a payment that earned partner commission: review it (the policy is not approved yet).",
                    key=f"partial_refund:{payment.id}:{refunded_total}", tenant_id=payment.tenant_id)  # fmt: skip
        return
    for entry in entries:
        await reverse(session, entry, reason="The customer's payment was refunded in full", actor=actor)


async def settle(session: AsyncSession, now: datetime | None = None) -> int:
    """Pending earnings whose hold is over, not refunded, and whose customer is live -> approved. Returns how many."""
    from app.subscriptions.models import PlanPayment, PlanRefund
    from app.subscriptions.payments import prepaid_payment

    if not program_on():
        return 0
    now = now or datetime.now(timezone.utc)
    rows = (
        await session.scalars(
            select(LedgerEntry)
            .where(LedgerEntry.status == "pending", LedgerEntry.kind != REVERSAL, LedgerEntry.hold_until <= now)
            .with_for_update(skip_locked=True)
        )
    ).all()
    moved = 0
    for entry in rows:
        if entry.plan_payment_id is not None:
            payment = await session.get(PlanPayment, entry.plan_payment_id)
            refunded = await session.scalar(
                select(func.coalesce(func.sum(PlanRefund.amount), 0)).where(PlanRefund.payment_id == entry.plan_payment_id)
            )
            if refunded:
                continue  # a refund is being looked at (full refunds were already reversed)
            # A sign-up's first month is refundable until the store goes live: wait for it.
            prepaid = await prepaid_payment(session, payment.tenant_id) if payment else None
            if prepaid is not None and prepaid.id == payment.id:
                continue
        entry.status, entry.status_changed_at, entry.status_changed_by = "approved", now, "system"
        moved += 1
    await session.commit()
    return moved
