"""Plans, features and limits brands subscribe to.

Prices are integer paise and final (no GST is added while the platform's plan
tax setting is 0%). Every brand on a list plan pays that plan's list price;
only Custom brands have per-tenant terms (app.subscriptions.models.CustomPlanTerms).
"""

from __future__ import annotations

from enum import Enum


class SubscriptionStatus(str, Enum):
    TRIALING = "TRIALING"
    ACTIVE = "ACTIVE"
    PAST_DUE = "PAST_DUE"
    CANCELLED = "CANCELLED"


SUBSCRIPTION_STATUSES = tuple(s.value for s in SubscriptionStatus)


class BillingPeriod(str, Enum):
    MONTHLY = "monthly"
    YEARLY = "yearly"


BILLING_PERIODS = tuple(p.value for p in BillingPeriod)


class Feature(str, Enum):
    """Everything a plan can switch on or off. The API checks these, not the console."""

    # Growth and above.
    CUSTOMER_ACCOUNTS = "customer_accounts"
    LOOKBOOKS = "lookbooks"
    CUSTOM_DOMAINS = "custom_domains"
    THEME_TEMPLATES_ALL = "theme_templates_all"
    THEME_EDITOR = "theme_editor"
    SHIPROCKET = "shiprocket"
    EMAIL_CAMPAIGNS = "email_campaigns"
    ABANDONED_CART_EMAILS = "abandoned_cart_emails"
    REVIEW_REQUEST_EMAILS = "review_request_emails"
    PHONE_OTP = "phone_otp"
    SHEETS_EXPORT = "sheets_export"
    GST_COD_REPORTS = "gst_cod_reports"
    CUSTOMER_TAGS = "customer_tags"
    TEAM_ROLES = "team_roles"
    AUDIT_LOG = "audit_log"
    AI_STUDIO = "ai_studio"
    # Pro and above.
    AI_CHAT = "ai_chat"
    FIRST_MONTH_REFUND = "first_month_refund"
    THEME_ADVANCED_SECTIONS = "theme_advanced_sections"
    THEME_CUSTOM_CSS = "theme_custom_css"
    PRIORITY_SUPPORT = "priority_support"


FEATURES = tuple(f.value for f in Feature)
FEATURE_LABELS = {
    Feature.CUSTOMER_ACCOUNTS.value: "Shopper sign-in and accounts",
    Feature.CUSTOM_DOMAINS.value: "Your own domain",
    Feature.LOOKBOOKS.value: "Lookbooks",
    Feature.SHIPROCKET.value: "Shiprocket shipping",
    Feature.EMAIL_CAMPAIGNS.value: "Email campaigns",
    Feature.ABANDONED_CART_EMAILS.value: "Abandoned-cart emails",
    Feature.REVIEW_REQUEST_EMAILS.value: "Review-request emails",
    Feature.PHONE_OTP.value: "Phone OTP sign-in",
    Feature.SHEETS_EXPORT.value: "Google Sheets order export",
    Feature.GST_COD_REPORTS.value: "GST and COD reports",
    Feature.CUSTOMER_TAGS.value: "Customer tags",
    Feature.TEAM_ROLES.value: "Team members and roles",
    Feature.AUDIT_LOG.value: "Activity log",
    Feature.AI_STUDIO.value: "AI studio",
    Feature.THEME_TEMPLATES_ALL.value: "Every store template",
    Feature.THEME_EDITOR.value: "Theme editor",
    Feature.AI_CHAT.value: "AI shopping assistant",
    Feature.FIRST_MONTH_REFUND.value: "7-day money-back on your first month",
    Feature.THEME_ADVANCED_SECTIONS.value: "Advanced store sections",
    Feature.THEME_CUSTOM_CSS.value: "Custom CSS",
    Feature.PRIORITY_SUPPORT.value: "Priority support",
}
FEATURE_DESCRIPTIONS = {
    Feature.CUSTOMER_ACCOUNTS.value: "Shoppers sign in (email, Google or phone), see their orders and keep a wishlist. Basic takes guest orders only.",
    Feature.CUSTOM_DOMAINS.value: "Serve your store at your own domain as well as brandname.ecommee.online.",
    Feature.LOOKBOOKS.value: "Styled photos with shoppable product pins on your home page.",
    Feature.SHIPROCKET.value: "Book couriers, print labels and track parcels with your Shiprocket account.",
    Feature.EMAIL_CAMPAIGNS.value: "Send email campaigns to customers who opted in.",
    Feature.ABANDONED_CART_EMAILS.value: "Remind shoppers about the bag they left behind.",
    Feature.REVIEW_REQUEST_EMAILS.value: "Ask customers for a review after delivery.",
    Feature.PHONE_OTP.value: "Let shoppers sign in with a one-time code sent to their phone.",
    Feature.SHEETS_EXPORT.value: "Copy every new order into a Google Sheet automatically.",
    Feature.GST_COD_REPORTS.value: "GST summaries for filing and cash-on-delivery collection reports.",
    Feature.CUSTOMER_TAGS.value: "Label customers (VIP, wholesale...) and filter by label.",
    Feature.TEAM_ROLES.value: "Add staff logins with their own roles and permissions.",
    Feature.AUDIT_LOG.value: "See who changed what in your store, and when.",
    Feature.AI_STUDIO.value: "Put your products on virtual models with AI try-on.",
    Feature.THEME_TEMPLATES_ALL.value: "Choose any of the store templates, not only Classic.",
    Feature.THEME_EDITOR.value: "Add, remove, reorder and restyle your store's sections, with a live preview.",
    Feature.AI_CHAT.value: "A chat on your store that helps shoppers find products.",
    Feature.FIRST_MONTH_REFUND.value: "Paid monthly and not happy? Get your first month's plan price back within 7 days of paying. The setup fee is not refunded.",
    Feature.THEME_ADVANCED_SECTIONS.value: "Video and size-chart sections on your store pages.",
    Feature.THEME_CUSTOM_CSS.value: "Add your own CSS on top of your store's theme.",
    Feature.PRIORITY_SUPPORT.value: "Your help requests go to the front of our queue.",
}
# Basic: one fixed template (Classic) on the brand's subdomain. A Basic store
# still sets its logo, colours, banners, announcement bar and WhatsApp number.
# Shoppers order as guests only (no sign-in, account pages or wishlist).
# Lookbooks start at Growth (limited by count, Limit.PUBLISHED_LOOKS); the
# lookbook section is not an advanced section.
BASIC_FEATURES: frozenset[Feature] = frozenset()
PRO_ONLY_FEATURES = frozenset({
    Feature.AI_CHAT, Feature.FIRST_MONTH_REFUND,
    Feature.THEME_ADVANCED_SECTIONS, Feature.THEME_CUSTOM_CSS, Feature.PRIORITY_SUPPORT,
})  # fmt: skip
GROWTH_FEATURES = frozenset(Feature) - PRO_ONLY_FEATURES
# Listed features that do not work in production yet (2026-12-12): no AI chat
# exists; AI studio and Shiprocket are parked behind FEATURE_* flags; phone OTP
# needs MSG91 and Sheets export a Google service account, neither configured.
# Pro does not include them until they ship; turn each back on (constants +
# migration) when it works live.
COMING_SOON_FEATURES = frozenset({
    Feature.AI_CHAT, Feature.AI_STUDIO, Feature.SHIPROCKET, Feature.PHONE_OTP, Feature.SHEETS_EXPORT,
})  # fmt: skip
PRO_FEATURES = frozenset(Feature) - COMING_SOON_FEATURES


class Limit(str, Enum):
    PRODUCTS = "products"
    STAFF = "staff"
    PUBLISHED_LOOKS = "published_looks"
    MESSAGES = "messages"  # WhatsApp/SMS per calendar month
    AI_IMAGES = "ai_images"  # AI try-on images per calendar month
    ORDERS = "orders"  # shopper orders per calendar month: a SOFT limit (see SOFT_LIMITS)


LIMIT_LABELS = {
    Limit.PRODUCTS.value: "products",
    Limit.STAFF.value: "staff logins",
    Limit.PUBLISHED_LOOKS.value: "published lookbooks",
    Limit.MESSAGES.value: "messages a month",
    Limit.AI_IMAGES.value: "AI images a month",
    Limit.ORDERS.value: "orders a month",
}
# Soft limits are never enforced: going over one never refuses anything (a
# shopper's order is always accepted). The merchant sees an upgrade banner and
# gets one email a month instead (app.subscriptions.order_limit).
SOFT_LIMITS = frozenset({Limit.ORDERS})
# The plan column that holds each limit (None in a column = unlimited).
LIMIT_COLUMNS = {
    Limit.PRODUCTS: "product_limit",
    Limit.STAFF: "staff_limit",
    Limit.PUBLISHED_LOOKS: "published_look_limit",
    Limit.MESSAGES: "monthly_message_quota",
    Limit.AI_IMAGES: "monthly_ai_images",
    Limit.ORDERS: "monthly_order_limit",
}


def _features(*on: Feature) -> dict[str, bool]:
    return {f.value: f in on for f in Feature}


ALL_FEATURES = _features(*Feature)
# The one-time setup fee is per plan, paid once with the first payment:
# ₹500 on Basic, ₹999 on Pro. Yearly is ten months' price until 31 Dec 2026
# (app.subscriptions.yearly_offer). Growth is hidden (no new sign-ups) since 2026-12-12.
# Only Basic is on sale (2026-12-12): Pro is hidden too (is_public false, so no
# self-serve checkout or sign-up); existing Pro and Custom stores keep their plan.

DEFAULT_PLANS: tuple[dict, ...] = (
    {
        "code": "BASIC", "name": "Basic", "monthly_price": 69900, "yearly_price": 699000, "setup_fee": 50000,
        "product_limit": 50, "staff_limit": 1, "published_look_limit": 0, "monthly_message_quota": 0,
        "monthly_order_limit": 100, "monthly_ai_images": 0, "monthly_ai_credits": 0, "store_limit": 1, "sort_order": 0, "is_active": True,
        "is_public": True, "features": _features(*BASIC_FEATURES),
    },
    {
        "code": "GROWTH", "name": "Growth", "monthly_price": 149900, "yearly_price": 1499000, "setup_fee": 50000,
        "product_limit": 500, "staff_limit": 3, "published_look_limit": 10, "monthly_message_quota": 500,
        "monthly_order_limit": 1000, "monthly_ai_images": 10, "monthly_ai_credits": 50, "store_limit": 1, "sort_order": 1, "is_active": True,
        "is_public": False, "features": _features(*GROWTH_FEATURES),
    },
    {
        "code": "PRO", "name": "Pro", "monthly_price": 169900, "yearly_price": 1699000, "setup_fee": 99900,
        "product_limit": 5000, "staff_limit": 10, "published_look_limit": None, "monthly_message_quota": 0,
        "monthly_order_limit": None, "monthly_ai_images": 0, "monthly_ai_credits": 0, "store_limit": 1, "sort_order": 2, "is_active": True,
        "is_public": False, "features": _features(*PRO_FEATURES),
    },
    # Per-tenant quote: prices, limits and features live in custom_plan_terms.
    {
        "code": "CUSTOM", "name": "Custom", "monthly_price": 0, "yearly_price": 0, "setup_fee": 0,
        "product_limit": None, "staff_limit": None, "published_look_limit": None, "monthly_message_quota": 0,
        "monthly_order_limit": None, "monthly_ai_images": 0, "monthly_ai_credits": 0, "store_limit": 1, "sort_order": 3, "is_active": True,
        "is_public": False, "features": ALL_FEATURES,
    },
    # Not offered: the platform operator's own (demo) store.
    {
        "code": "PLATFORM", "name": "Platform (internal)", "monthly_price": 0, "yearly_price": 0, "setup_fee": 0,
        "product_limit": None, "staff_limit": None, "published_look_limit": None, "monthly_message_quota": 100000,
        "monthly_order_limit": None, "monthly_ai_images": 1000, "monthly_ai_credits": 1500, "store_limit": 1, "sort_order": 9, "is_active": False,
        "is_public": False, "features": ALL_FEATURES,
    },
)  # fmt: skip

PUBLIC_PLAN_CODES = ("BASIC",)
CUSTOM_PLAN = "CUSTOM"
# Every new brand starts here, on a free trial with no payment details.
NEW_BRAND_PLAN = "BASIC"
DEFAULT_TRIAL_DAYS = 7  # operators can change it (platform_settings.trial_days)
# A renewal that failed (or a period paid by hand that ran out) keeps the
# store open this long before it pauses.
PAST_DUE_GRACE_DAYS = 7
LEGACY_PLAN = "PLATFORM"
# Plans retired on 2026-11-12; rows are kept (is_active = false) for history.
RETIRED_PLANS = ("FREE", "STARTER", "FREE_TRIAL")


# Prepaid packs (platform's Razorpay account, one-time payments). Prices in paise, final.
PACKS: dict[str, dict] = {
    "MESSAGES_1000": {"kind": "message", "credits": 1000, "price": 39900, "label": "1,000 messages"},
    "AI_IMAGES_50": {"kind": "ai_image", "credits": 50, "price": 99900, "label": "50 AI images"},
}
