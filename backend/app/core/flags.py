"""Platform feature flags: parked features stay in the code, switched off for everyone.

    FEATURE_SHIPROCKET=true   # courier booking, labels, tracking sync
    FEATURE_AI_STUDIO=true    # FASHN try-on, AI image quotas and packs

All default to off. While a flag is off:
- its API endpoints answer 403 FEATURE_DISABLED (route dependency `flag_required`);
- its scheduled jobs don't run (`enabled()` in the job);
- the plan catalogue, billing limits, packs, setup checklist and integrations
  list leave it out, and the console hides its menu items (GET /platform/flags).

A flag is not a plan feature: a plan may include Shiprocket, but nobody gets it
while the flag is off. The test suite forces every flag on (tests/conftest.py)
so the parked features' own tests keep running; tests/core/test_flags.py
checks the off state.
"""

from __future__ import annotations

from enum import Enum

from fastapi import Depends

from app.core.config import get_settings
from app.core.error_codes import CommonErrorCode
from app.core.exceptions import PermissionDeniedError


class PlatformFlag(str, Enum):
    SHIPROCKET = "shiprocket"
    AI_STUDIO = "ai_studio"  # every AI feature (try-on studio, AI chat)
    WHATSAPP_API = "whatsapp_api"
    SMS_OTP = "sms_otp"
    VIDEO_UPLOADS = "video_uploads"
    FREE_DOMAINS = "free_domains"
    RAZORPAY_OAUTH = "razorpay_oauth"
    REFERRALS = "referrals"
    # The Referral Partner Program: off until its compensation model has had legal review.
    PARTNERS = "partners"
    # Ordering on WhatsApp: "Order on WhatsApp" button, WhatsApp checkout, WA- order requests.
    WHATSAPP_ORDERS = "whatsapp_orders"
    # Stores billed by hand pause 7 days after the due date (the team can give extra days).
    LATE_PAUSE = "late_pause"
    # Order confirmation emails to shoppers of Pro stores.
    SHOPPER_ORDER_EMAILS = "shopper_order_emails"
    # Extras on the plan's bill (app.subscriptions.extras), and the product feed and email campaigns they sell.
    PAID_EXTRAS = "paid_extras"
    # Create a client and send them a private link (app.client_links), with its price list.
    CLIENT_LINKS = "client_links"
    # Anyone can register a store on the website; off: only through a private client link.
    PUBLIC_SIGNUP = "public_signup"
    # Expiry dates of own domains, and reminders to renew them (app.stores.expiry).
    DOMAIN_REMINDERS = "domain_reminders"
    # The owner's daily summary, GST invoices numbered in order, and Quick answers (Pro).
    DAILY_SUMMARY = "daily_summary"
    GST_INVOICES = "gst_invoices"
    ASSISTANT = "assistant"
    CUSTOM_PRICES = "custom_prices"


LABELS = {
    PlatformFlag.SHIPROCKET: "Shiprocket shipping",
    PlatformFlag.AI_STUDIO: "AI features",
    PlatformFlag.WHATSAPP_API: "Automatic WhatsApp messages",
    PlatformFlag.SMS_OTP: "SMS OTP sign-in",
    PlatformFlag.VIDEO_UPLOADS: "Video uploads",
    PlatformFlag.FREE_DOMAINS: "Free domains",
    PlatformFlag.RAZORPAY_OAUTH: "Connect with Razorpay",
    PlatformFlag.REFERRALS: "Referral rewards",
    PlatformFlag.PARTNERS: "Referral Partner Program",
    PlatformFlag.WHATSAPP_ORDERS: "Ordering on WhatsApp",
    PlatformFlag.LATE_PAUSE: "Pausing stores that pay late",
    PlatformFlag.SHOPPER_ORDER_EMAILS: "Order emails to shoppers",
    PlatformFlag.PAID_EXTRAS: "This extra",
    PlatformFlag.CLIENT_LINKS: "Client links",
    PlatformFlag.PUBLIC_SIGNUP: "Sign-up on the website",
    PlatformFlag.DOMAIN_REMINDERS: "Domain expiry reminders",
    PlatformFlag.DAILY_SUMMARY: "The daily summary",
    PlatformFlag.GST_INVOICES: "Numbered GST invoices",
    PlatformFlag.ASSISTANT: "Quick answers",
    PlatformFlag.CUSTOM_PRICES: "Custom prices on the website",
}

# Plan features (app.subscriptions.constants.Feature values) that a flag parks.
PARKED_FEATURES: dict[PlatformFlag, tuple[str, ...]] = {
    PlatformFlag.SHIPROCKET: ("shiprocket",),
    PlatformFlag.AI_STUDIO: ("ai_studio", "ai_chat"),
    PlatformFlag.SMS_OTP: ("phone_otp",),
    PlatformFlag.WHATSAPP_ORDERS: ("whatsapp_order_button", "whatsapp_order_requests"),
    PlatformFlag.PAID_EXTRAS: ("product_feed", "email_campaigns"),
    # Automatic WhatsApp/SMS messages to shoppers are what the message quota pays for.
}
# Metered limits and packs that a flag parks.
PARKED_LIMITS = {PlatformFlag.AI_STUDIO: "ai_images", PlatformFlag.WHATSAPP_API: "messages"}
PARKED_PACK_KINDS = {PlatformFlag.AI_STUDIO: "ai_image", PlatformFlag.WHATSAPP_API: "message"}


def enabled(flag: PlatformFlag) -> bool:
    settings = get_settings()
    return bool(getattr(settings, f"feature_{flag.value}", False))


def all_flags() -> dict[str, bool]:
    return {flag.value: enabled(flag) for flag in PlatformFlag}


def disabled_features() -> frozenset[str]:
    return frozenset(feature for flag, features in PARKED_FEATURES.items() if not enabled(flag) for feature in features)


def disabled_limits() -> frozenset[str]:
    return frozenset(limit for flag, limit in PARKED_LIMITS.items() if not enabled(flag))


def disabled_pack_kinds() -> frozenset[str]:
    return frozenset(kind for flag, kind in PARKED_PACK_KINDS.items() if not enabled(flag))


def require_enabled(flag: PlatformFlag) -> None:
    if not enabled(flag):
        raise PermissionDeniedError(
            f"{LABELS[flag]} isn't available yet.",
            error_code=CommonErrorCode.FEATURE_DISABLED,
            details=[{"reason": "feature_disabled", "flag": flag.value}],
        )


def flag_required(flag: PlatformFlag):
    """A route dependency: 403 FEATURE_DISABLED while the flag is off."""

    async def gate() -> None:
        require_enabled(flag)

    gate.__name__ = f"flag_{flag.value}"
    return Depends(gate)


# Announced as "Launching soon", included in Pro: feature -> its label setting.
ANNOUNCED = {PlatformFlag.WHATSAPP_API: "launching_soon_whatsapp", PlatformFlag.ASSISTANT: "launching_soon_assistant"}


def launching_soon() -> dict[str, bool]:
    """Which labels to show: the setting is on and the feature itself is still off. A label never opens anything."""
    settings = get_settings()
    return {f"{flag.value}_soon": bool(getattr(settings, name)) and not enabled(flag) for flag, name in ANNOUNCED.items()}


# ------------------------------------------------------------------ API

from fastapi import APIRouter  # noqa: E402

from app.core.responses import ApiResponse, ok  # noqa: E402

router = APIRouter(tags=["Platform"])


@router.get("/platform/flags", response_model=ApiResponse[dict[str, bool]], summary="Which parked platform features are on")
async def get_flags() -> ApiResponse[dict[str, bool]]:
    """Public and tenant-free: the console hides parked features with it. Not a secret."""
    return ok({**all_flags(), **launching_soon()}, message="Platform flags")
