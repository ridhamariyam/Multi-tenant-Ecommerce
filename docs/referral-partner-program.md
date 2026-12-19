# Referral Partner Program

Status: **built and tested, switched off** (`FEATURE_PARTNERS=false`). Turn it on only after
legal review of the compensation model and the draft terms (`admin-frontend/src/features/partner/PartnerTerms.tsx`).

It is separate from the merchant "refer a business" programme (`?ref=`, `FEATURE_REFERRALS`).
A sign-up can carry both codes; nothing combines or stacks them. Rules for their coexistence
are not decided yet.

## Rules in force (Basic, rule v1 seeded 19 Dec 2026)

| Who | Amount | When |
|---|---|---|
| Partner who brought the customer | ₹150 | each verified monthly payment, at most 12 paid months |
| That partner's inviter | ₹100 | once, at the customer's first verified payment |
| The inviter's inviter | ₹50 | once, at the customer's first verified payment |

* Max 3 direct partners per partner, enforced by a unique (parent, slot) constraint under a row lock.
* Recruiting partners earns nothing.
* Pro and Custom have no amounts (blank = nothing earned + an alert). Yearly payments, plan changes and
  returning after a lapse earn nothing yet (alert). These were not decided.
* A customer is linked once, at sign-up (`partner_code`) or by a super admin (audited). It is never moved.
* Self-referral (same email or phone) is refused and alerted.
* Terms are frozen per customer at its first payment (`partner_commission_contracts`). A new rule version
  changes only customers whose first payment comes later.

## Money flow

`pending` (7-day hold, and until the store is live: the first month is refundable until then)
→ `approved` (hourly job `partner-earnings`) → `available` (super admin releases) → `processing`
(partner asks for a payout) → `paid` (super admin records the manual transfer with its UTR).

Refunds: a full refund reverses what that payment earned. Paid amounts become a negative available
row, taken off the next payout. Partial refunds raise an alert only.
Failed or rejected payouts return the rows to `available`.

Every ledger row has a unique idempotency key, and one commission is allowed per contract per month (partial
unique index). Webhook retries and the confirm call therefore cannot pay twice. There can be only one open
payout per partner (partial unique index).

## Where things are

* Backend: `backend/app/partners/` (models, earnings, service, portal, router `/partner`, admin_router `/platform/partners`).
  Migration `f3c5e7a9b1d2` (new tables only + rule seed). Hooks: `subscriptions/payments.py` (record_payment, record_refund),
  `brands/service.py` (sign-up), scheduler job `partner-earnings` (only while the flag is on).
* Console: `/admin/partner/...` (portal, own login), Super admin → Partners tab.
* Tests: `backend/tests/brands/test_partners.py`, `admin-frontend/src/features/partner/*.test.tsx`, `PartnersTab.test.tsx`.

## Before switching on

1. Legal review: compensation model (two levels, caps), terms text, tax (TDS on commissions), and the claims
   in the portal and kit (no income promises).
2. Decide: Pro/Custom amounts, yearly, reactivation, upgrades/downgrades, partial refunds, payout minimum and
   schedule, and how this coexists with `?ref=` rewards.
3. Add marketing kit items (Super admin → Partners → Marketing kit).
4. Set `FEATURE_PARTNERS=true` on the api service. The console reads the flag from `/platform/flags`.

To switch off again: `FEATURE_PARTNERS=false`. Data stays; earning, sign-up and log-in stop.
