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
    """Everything a plan can switch on or off. The API checks these, not the console.

    Which plan gets what is set once, below (BASIC_FEATURES, PRO_FEATURES,
    EXTRA_FEATURES, NOT_INCLUDED_FEATURES), from "Ecommee plans and how it works".
    """

    # Every plan (Basic and up).
    WHATSAPP_ORDER_BUTTON = "whatsapp_order_button"  # "Order on WhatsApp" on product pages
    POWERED_BY_FOOTER = "powered_by_footer"  # small "Powered by Ecommee" in the footer (Basic only)
    PRIORITY_SUPPORT = "priority_support"  # WhatsApp support button in the console
    AUDIT_LOG = "audit_log"  # internal: who changed what
    # Pro (and Custom).
    ADS_TRACKING = "ads_tracking"  # Meta Pixel + Google Analytics on the storefront
    ABANDONED_CART_LIST = "abandoned_cart_list"  # carts left behind, one-tap WhatsApp follow-up
    PRODUCT_FEED = "product_feed"  # Instagram / Google Merchant Center product feed
    COUPONS = "coupons"
    CUSTOMER_ACCOUNTS = "customer_accounts"  # Google or email sign-in, order history
    BULK_UPLOAD = "bulk_upload"  # products from an Excel sheet
    CUSTOM_DOMAINS = "custom_domains"
    THEME_TEMPLATES_ALL = "theme_templates_all"  # the template gallery
    TEAM_ROLES = "team_roles"  # staff logins with permissions
    ORDER_EMAILS = "order_emails"  # order confirmation emails to shoppers
    # Extras outside the plans: off on Basic and Pro, switched on per Custom client.
    LOOKBOOKS = "lookbooks"
    THEME_EDITOR = "theme_editor"
    THEME_CUSTOM_CSS = "theme_custom_css"
    THEME_ADVANCED_SECTIONS = "theme_advanced_sections"
    EMAIL_CAMPAIGNS = "email_campaigns"
    ABANDONED_CART_EMAILS = "abandoned_cart_emails"
    REVIEW_REQUEST_EMAILS = "review_request_emails"
    CUSTOMER_TAGS = "customer_tags"
    GST_COD_REPORTS = "gst_cod_reports"
    SHEETS_EXPORT = "sheets_export"
    WHATSAPP_ORDER_REQUESTS = "whatsapp_order_requests"  # WhatsApp checkout saved; store confirms the payment
    # Not included right now (paid per use): off for every plan, parked behind
    # platform flags (app.core.flags). Code kept for later.
    SHIPROCKET = "shiprocket"
    PHONE_OTP = "phone_otp"
    AI_STUDIO = "ai_studio"
    AI_CHAT = "ai_chat"
    # Switched off completely (against Ecommee's terms): no plan has it.
    FIRST_MONTH_REFUND = "first_month_refund"


FEATURES = tuple(f.value for f in Feature)
FEATURE_LABELS = {
    Feature.WHATSAPP_ORDER_BUTTON.value: "\"Order on WhatsApp\" button",
    Feature.POWERED_BY_FOOTER.value: "\"Powered by Ecommee\" footer",
    Feature.PRIORITY_SUPPORT.value: "Priority support on WhatsApp",
    Feature.AUDIT_LOG.value: "Activity log",
    Feature.ADS_TRACKING.value: "Ads tracking (Meta Pixel and Google Analytics)",
    Feature.ABANDONED_CART_LIST.value: "Abandoned cart list",
    Feature.PRODUCT_FEED.value: "Instagram and Google product feed",
    Feature.COUPONS.value: "Coupons and discount codes",
    Feature.CUSTOMER_ACCOUNTS.value: "Customer accounts (Google or email login)",
    Feature.BULK_UPLOAD.value: "Bulk product upload from Excel",
    Feature.CUSTOM_DOMAINS.value: "Your own domain",
    Feature.THEME_TEMPLATES_ALL.value: "Template gallery",
    Feature.TEAM_ROLES.value: "Staff logins",
    Feature.ORDER_EMAILS.value: "Order confirmation emails to shoppers",
    Feature.LOOKBOOKS.value: "Lookbooks",
    Feature.THEME_EDITOR.value: "Theme editor",
    Feature.THEME_CUSTOM_CSS.value: "Custom CSS",
    Feature.THEME_ADVANCED_SECTIONS.value: "Advanced store sections",
    Feature.EMAIL_CAMPAIGNS.value: "Email campaigns",
    Feature.ABANDONED_CART_EMAILS.value: "Abandoned-cart emails",
    Feature.REVIEW_REQUEST_EMAILS.value: "Review-request emails",
    Feature.CUSTOMER_TAGS.value: "Customer tags",
    Feature.GST_COD_REPORTS.value: "GST and COD reports",
    Feature.SHEETS_EXPORT.value: "Google Sheets order export",
    Feature.WHATSAPP_ORDER_REQUESTS.value: "WhatsApp order requests with payment confirmation",
    Feature.SHIPROCKET.value: "Shiprocket shipping",
    Feature.PHONE_OTP.value: "Phone OTP sign-in",
    Feature.AI_STUDIO.value: "AI studio",
    Feature.AI_CHAT.value: "AI shopping assistant",
    Feature.FIRST_MONTH_REFUND.value: "Money-back on the first month",
}
FEATURE_DESCRIPTIONS = {
    Feature.WHATSAPP_ORDER_BUTTON.value: "Shoppers can send you an order on WhatsApp from any product page.",
    Feature.POWERED_BY_FOOTER.value: "A small \"Powered by Ecommee\" line in your store's footer.",
    Feature.PRIORITY_SUPPORT.value: "Reach the Ecommee team on WhatsApp from your dashboard.",
    Feature.AUDIT_LOG.value: "See who changed what in your store, and when.",
    Feature.ADS_TRACKING.value: "Add your Meta Pixel and Google Analytics IDs to see which ads bring buyers.",
    Feature.ABANDONED_CART_LIST.value: "See who left items in their cart and follow up on WhatsApp in one tap.",
    Feature.PRODUCT_FEED.value: "A product feed for your Instagram shop and Google Merchant Center.",
    Feature.COUPONS.value: "Percentage or flat discount codes with expiry, usage limits and a minimum order.",
    Feature.CUSTOMER_ACCOUNTS.value: "Shoppers sign in with Google or email and see their orders. Guest checkout still works.",
    Feature.BULK_UPLOAD.value: "Upload many products at once from an Excel sheet.",
    Feature.CUSTOM_DOMAINS.value: "Your store at your own domain (for example theirshop.com). We set it up.",
    Feature.THEME_TEMPLATES_ALL.value: "Choose a template from the gallery; we adapt it to your brand.",
    Feature.TEAM_ROLES.value: "Staff logins with their own permissions.",
    Feature.ORDER_EMAILS.value: "Shoppers get an email with their order details and a tracking link.",
    Feature.LOOKBOOKS.value: "Styled photos with shoppable product pins on your home page.",
    Feature.THEME_EDITOR.value: "Add, remove, reorder and restyle your store's sections, with a live preview.",
    Feature.THEME_CUSTOM_CSS.value: "Add your own CSS on top of your store's theme.",
    Feature.THEME_ADVANCED_SECTIONS.value: "Video and size-chart sections on your store pages.",
    Feature.EMAIL_CAMPAIGNS.value: "Send email campaigns to customers who opted in.",
    Feature.ABANDONED_CART_EMAILS.value: "Remind shoppers about the bag they left behind by email.",
    Feature.REVIEW_REQUEST_EMAILS.value: "Ask customers for a review after delivery.",
    Feature.CUSTOMER_TAGS.value: "Label customers (VIP, wholesale...) and filter by label.",
    Feature.GST_COD_REPORTS.value: "GST summaries for filing and cash-on-delivery collection reports.",
    Feature.SHEETS_EXPORT.value: "Copy every new order into a Google Sheet automatically.",
    Feature.WHATSAPP_ORDER_REQUESTS.value: "Orders sent on WhatsApp are saved with an ID; confirm the payment in your dashboard and the order is made.",
    Feature.SHIPROCKET.value: "Book couriers, print labels and track parcels with your Shiprocket account.",
    Feature.PHONE_OTP.value: "Let shoppers sign in with a one-time code sent to their phone.",
    Feature.AI_STUDIO.value: "Put your products on virtual models with AI try-on.",
    Feature.AI_CHAT.value: "A chat on your store that helps shoppers find products.",
    Feature.FIRST_MONTH_REFUND.value: "Not offered.",
}
# The plans, as in "Ecommee plans and how it works" (single source of truth).
# Basic: one brand-matched template on an Ecommee subdomain, guest checkout,
# COD, Razorpay (the merchant's own account), Order on WhatsApp, order
# dashboard with simple reports, priority WhatsApp support, "Powered by Ecommee",
# bulk product upload from Excel (every plan since 2026-12-19).
BASIC_FEATURES: frozenset[Feature] = frozenset({
    Feature.WHATSAPP_ORDER_BUTTON, Feature.POWERED_BY_FOOTER, Feature.PRIORITY_SUPPORT, Feature.AUDIT_LOG,
    Feature.BULK_UPLOAD,
})  # fmt: skip
PRO_ONLY_FEATURES: frozenset[Feature] = frozenset({
    Feature.ADS_TRACKING, Feature.ABANDONED_CART_LIST, Feature.PRODUCT_FEED, Feature.COUPONS,
    Feature.CUSTOMER_ACCOUNTS, Feature.CUSTOM_DOMAINS, Feature.THEME_TEMPLATES_ALL,
    Feature.TEAM_ROLES, Feature.ORDER_EMAILS,
})  # fmt: skip
# Pro: everything in Basic except the "Powered by" footer, plus the Pro tools.
PRO_FEATURES: frozenset[Feature] = (BASIC_FEATURES - {Feature.POWERED_BY_FOOTER}) | PRO_ONLY_FEATURES
# Outside every plan: off on Basic and Pro; the team switches each on per Custom client.
EXTRA_FEATURES: frozenset[Feature] = frozenset({
    Feature.LOOKBOOKS, Feature.THEME_EDITOR, Feature.THEME_CUSTOM_CSS, Feature.THEME_ADVANCED_SECTIONS,
    Feature.EMAIL_CAMPAIGNS, Feature.ABANDONED_CART_EMAILS, Feature.REVIEW_REQUEST_EMAILS,
    Feature.CUSTOMER_TAGS, Feature.GST_COD_REPORTS, Feature.SHEETS_EXPORT, Feature.WHATSAPP_ORDER_REQUESTS,
})  # fmt: skip
# "Not included right now": no plan has them (platform flags keep them off too).
NOT_INCLUDED_FEATURES: frozenset[Feature] = frozenset({
    Feature.SHIPROCKET, Feature.PHONE_OTP, Feature.AI_STUDIO, Feature.AI_CHAT,
})  # fmt: skip
# Never offered, on any plan, Custom included.
NEVER_FEATURES: frozenset[Feature] = frozenset({Feature.FIRST_MONTH_REFUND})
# What a Custom client may have switched on: Pro, plus the extras.
CUSTOM_ALLOWED_FEATURES: frozenset[Feature] = PRO_FEATURES | EXTRA_FEATURES
# Kept for older imports: features that were "coming soon" on Pro.
COMING_SOON_FEATURES = NOT_INCLUDED_FEATURES
GROWTH_FEATURES = PRO_FEATURES


class Limit(str, Enum):
    PRODUCTS = "products"
    STAFF = "staff"
    PUBLISHED_LOOKS = "published_looks"
    MESSAGES = "messages"  # WhatsApp/SMS per calendar month
    AI_IMAGES = "ai_images"  # AI try-on images per calendar month
    ORDERS = "orders"  # shopper orders per calendar month: a SOFT limit (see SOFT_LIMITS)
    PHOTOS = "photos"  # photos per product (checked per product, not per store)


LIMIT_LABELS = {
    Limit.PRODUCTS.value: "products",
    Limit.STAFF.value: "staff logins",
    Limit.PUBLISHED_LOOKS.value: "published lookbooks",
    Limit.MESSAGES.value: "messages a month",
    Limit.AI_IMAGES.value: "AI images a month",
    Limit.ORDERS.value: "orders a month",
    Limit.PHOTOS.value: "photos per product",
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
    Limit.PHOTOS: "photo_limit",
}
# Limits counted per product rather than across the store.
PER_PRODUCT_LIMITS = frozenset({Limit.PHOTOS})


def _features(*on: Feature) -> dict[str, bool]:
    return {f.value: f in on for f in Feature}


ALL_FEATURES = _features(*Feature)
# Internal plans (the platform's own store) get everything a client could have.
INTERNAL_FEATURES = _features(*(CUSTOM_ALLOWED_FEATURES - {Feature.POWERED_BY_FOOTER}))
# Prices are integer paise, and the subscription_plans rows are the one source of
# truth (the console, the website, sign-up, receipts and emails read them; the
# team edits them in the console). These are only the seed values.
# Sign-up pays the setup fee and the first month together (setup_fee.py).
# Basic ₹699 a month, setup ₹500 (₹1,199 at sign-up), 7 days, 1 free revision.
# Pro ₹1,499 a month, setup ₹500 (₹1,999 at sign-up), 7 days, 2 free revisions.
# Custom: quoted per client (custom_plan_terms), from ₹1,999 a month and a ₹9,999
# setup (₹11,998 to start), 2 free revisions.
# Yearly: Basic ₹7,699 (saves ₹689), Pro ₹16,499 (saves ₹1,489), since migration
# b3d5f7a9c1e4 (22 Dec 2026). The December 2026 offer (10 months) ended
# early on 19 Dec 2026 (migration e2b4c6d8f0a1); brands already paying yearly keep their price.
# Growth was retired (2026-12-17): no plan has its code any more; it stays as
# an inactive row for history and its stores moved to Pro.
# Pro went on sale (f3a5b7c9d1e3) once ads tracking and the abandoned cart
# list were built and tested.

DEFAULT_PLANS: tuple[dict, ...] = (
    {
        "code": "BASIC", "name": "Basic", "monthly_price": 69900, "yearly_price": 769900, "setup_fee": 50000,
        "product_limit": 100, "photo_limit": 3, "staff_limit": 1, "published_look_limit": 0, "monthly_message_quota": 0,
        "monthly_order_limit": 100, "monthly_ai_images": 0, "monthly_ai_credits": 0, "store_limit": 1, "sort_order": 0, "is_active": True,
        "is_public": True, "features": _features(*BASIC_FEATURES),
    },
    {
        "code": "GROWTH", "name": "Growth (retired)", "monthly_price": 149900, "yearly_price": 1499000, "setup_fee": 150000,
        "product_limit": 500, "photo_limit": 6, "staff_limit": 2, "published_look_limit": None, "monthly_message_quota": 0,
        "monthly_order_limit": 1000, "monthly_ai_images": 0, "monthly_ai_credits": 0, "store_limit": 1, "sort_order": 1, "is_active": False,
        "is_public": False, "features": _features(*PRO_FEATURES),
    },
    {
        "code": "PRO", "name": "Pro", "monthly_price": 149900, "yearly_price": 1649900, "setup_fee": 50000,
        "product_limit": 1000, "photo_limit": 6, "staff_limit": 2, "published_look_limit": None, "monthly_message_quota": 0,
        "monthly_order_limit": 1000, "monthly_ai_images": 0, "monthly_ai_credits": 0, "store_limit": 1, "sort_order": 2, "is_active": True,
        "is_public": True, "features": _features(*PRO_FEATURES),
    },
    # Per-client quote: prices, limits and features live in custom_plan_terms
    # (these are only the starting values the team edits).
    {
        "code": "CUSTOM", "name": "Custom", "monthly_price": 199900, "yearly_price": 1999000, "setup_fee": 999900,
        "product_limit": 500, "photo_limit": 6, "staff_limit": 2, "published_look_limit": None, "monthly_message_quota": 0,
        "monthly_order_limit": 1000, "monthly_ai_images": 0, "monthly_ai_credits": 0, "store_limit": 1, "sort_order": 3, "is_active": True,
        "is_public": False, "features": _features(*PRO_FEATURES),
    },
    # Not offered: the platform operator's own store.
    {
        "code": "PLATFORM", "name": "Platform (internal)", "monthly_price": 0, "yearly_price": 0, "setup_fee": 0,
        "product_limit": None, "photo_limit": None, "staff_limit": None, "published_look_limit": None, "monthly_message_quota": 0,
        "monthly_order_limit": None, "monthly_ai_images": 0, "monthly_ai_credits": 0, "store_limit": 1, "sort_order": 9, "is_active": False,
        "is_public": False, "features": INTERNAL_FEATURES,
    },
)  # fmt: skip

# Setup time and free revision rounds per plan (Custom: set per project).
PLAN_SETUP_DAYS = {"BASIC": 7, "PRO": 7, "CUSTOM": 30}
PLAN_FREE_REVISIONS = {"BASIC": 1, "PRO": 2, "CUSTOM": 2}
RETIRED_TO = {"GROWTH": "PRO"}  # plan code -> where its stores moved
# Ecommee's WhatsApp support number (merchant console button, upgrade prompts).
SUPPORT_WHATSAPP = "919037206737"

PUBLIC_PLAN_CODES = ("BASIC",)
# Plans a client moves between without a quote (upgrade prompts name the cheapest that fits).
UPGRADE_PLAN_CODES = ("BASIC", "PRO")
CUSTOM_PLAN = "CUSTOM"
# Every new brand starts here, unpaid: private to its owner until it pays (service.never_paid).
NEW_BRAND_PLAN = "BASIC"
DEFAULT_TRIAL_DAYS = 7  # no longer used for anything a client sees: there is no free trial
# A renewal that failed (or a period paid by hand that ran out) keeps the
# store open this long before it pauses.
PAST_DUE_GRACE_DAYS = 7
LEGACY_PLAN = "PLATFORM"
# Plans retired on 2026-11-12; rows are kept (is_active = false) for history.
RETIRED_PLANS = ("FREE", "STARTER", "FREE_TRIAL", "GROWTH")


# Prepaid packs (platform's Razorpay account, one-time payments). Prices in paise, final.
PACKS: dict[str, dict] = {
    "MESSAGES_1000": {"kind": "message", "credits": 1000, "price": 39900, "label": "1,000 messages"},
    "AI_IMAGES_50": {"kind": "ai_image", "credits": 50, "price": 99900, "label": "50 AI images"},
}
