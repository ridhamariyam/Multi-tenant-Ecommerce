"""Referral Partner Program constants. Amounts are integer paise."""

from __future__ import annotations

MAX_DIRECT_PARTNERS = 3  # direct referral partners per partner (customers are unlimited)
MAX_REWARD_LEVELS = 2  # one-time rewards go at most two levels up from the acquiring partner

PARTNER_STATUSES = ("pending", "active", "suspended")
ATTRIBUTION_STATUSES = ("pending", "confirmed", "void")

# Ledger rows: what was earned, and reversals of it (negative amounts).
SALES_COMMISSION = "sales_commission"  # the acquiring partner, per paid month
REFERRAL_REWARD_L1 = "reward_level1"  # once, the acquiring partner's parent
REFERRAL_REWARD_L2 = "reward_level2"  # once, that parent's parent
REVERSAL = "reversal"
LEDGER_KINDS = (SALES_COMMISSION, REFERRAL_REWARD_L1, REFERRAL_REWARD_L2, REVERSAL)

# pending (refund window) -> approved (window over, not refunded) -> available (the team
# released it) -> processing (in a payout request) -> paid. reversed: undone by a reversal
# row; rejected: the team refused it (with a reason).
LEDGER_STATUSES = ("pending", "approved", "available", "processing", "paid", "reversed", "rejected")

PAYOUT_METHODS = ("upi", "bank")
PAYOUT_STATUSES = ("requested", "approved", "paid", "failed", "rejected")
ALERT_STATUSES = ("open", "resolved")

# Basic, as decided (2026-12-19): Rs 150 a paid month for 12 months; Rs 100 and Rs 50 once
# to the two partners above. Pro and Custom are seeded with no amounts (not decided).
SEED_RULES = (
    {"plan_code": "BASIC", "monthly_commission": 15000, "commission_months": 12, "level1_reward": 10000, "level2_reward": 5000},
    {"plan_code": "PRO", "monthly_commission": None, "commission_months": 12, "level1_reward": None, "level2_reward": None},
    {"plan_code": "CUSTOM", "monthly_commission": None, "commission_months": 12, "level1_reward": None, "level2_reward": None},
)

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
CODE_LENGTH = 7
CODE_PREFIX = "EP"  # partner codes never look like a store address (merchant referrals use ?ref=<store>)
