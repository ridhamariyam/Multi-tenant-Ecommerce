"""The WhatsApp message templates. MSG91 (Meta) must approve each one before it can be sent.

Names, order of values and buttons here are what is submitted; the exact text for the
submission is in docs/whatsapp-templates.md, checked against this list by a test.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Template:
    name: str
    category: str  # UTILITY | MARKETING
    text: str
    samples: tuple[str, ...]
    button: str | None = None  # opens ecommee.online/w/<code>
    stop: bool = False  # a "Stop offers" quick reply

    @property
    def values(self) -> int:
        return len(self.samples)


ORDER_CONFIRMED, ORDER_SHIPPED, ORDER_DELIVERED = "order_confirmed", "order_shipped", "order_delivered"
COD_CONFIRM, CART_REMINDER, OFFER_MESSAGE = "cod_confirm", "cart_reminder", "store_offer"
DAILY_SUMMARY, DOMAIN_EXPIRY = "daily_summary", "domain_expiry"

TEMPLATES: dict[str, Template] = {
    ORDER_CONFIRMED: Template(
        "ecommee_order_confirmed", "UTILITY",
        "Hi {{1}}, your order {{2}} from {{3}} is confirmed. Total: {{4}}. We'll message you when it ships.",
        ("Asha", "ORD-1001", "Asha Silks", "₹1,250"), "Track order"),
    ORDER_SHIPPED: Template(
        "ecommee_order_shipped", "UTILITY",
        "Hi {{1}}, your order {{2}} from {{3}} has been shipped. {{4}} Tap below to track it.",
        ("Asha", "ORD-1001", "Asha Silks", "Courier: DTDC, tracking number D123456."), "Track order"),
    ORDER_DELIVERED: Template(
        "ecommee_order_delivered", "UTILITY",
        "Hi {{1}}, your order {{2}} from {{3}} has been delivered. Thank you for shopping with us.",
        ("Asha", "ORD-1001", "Asha Silks"), "View order"),
    COD_CONFIRM: Template(
        "ecommee_cod_confirm", "UTILITY",
        "Hi {{1}}, {{3}} received your cash on delivery order {{2}} for {{4}}. Please tap below to confirm it, so the shop can send it.",
        ("Asha", "ORD-1001", "Asha Silks", "₹1,250"), "Confirm order"),
    CART_REMINDER: Template(
        "ecommee_cart_reminder", "MARKETING",
        "Hi {{1}}, you left something in your bag at {{2}}. Your items are still there. Tap below to finish your order.",
        ("Asha", "Asha Silks"), "Open my bag", stop=True),
    OFFER_MESSAGE: Template(
        "ecommee_store_offer", "MARKETING",
        "Hi {{1}}, a message from {{2}}: {{3}} Tap Stop offers if you don't want these messages.",
        ("Asha", "Asha Silks", "All cotton sarees are 20% off until Sunday."), "Visit store", stop=True),
    DAILY_SUMMARY: Template(
        "ecommee_daily_summary", "UTILITY",
        "{{1}}: your summary for {{2}}. Orders: {{3}}. Sales: {{4}}. Low stock: {{5}}. Open your dashboard for the details.",
        ("Asha Silks", "23 December", "12", "₹14,500", "3 products"), "Open dashboard"),
    DOMAIN_EXPIRY: Template(
        "ecommee_domain_expiry", "UTILITY",
        "{{1}}. {{2}} This is a reminder from Ecommee about your store's web address.",
        ("ashasilks.in expires in 7 days", "Renew it with the company you bought it from."), None),
}  # fmt: skip
