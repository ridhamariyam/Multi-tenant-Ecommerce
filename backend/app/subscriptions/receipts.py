"""A simple payment receipt PDF for a plan payment (from Ecommee to the brand).

No GST lines while the platform's plan tax is 0%: the receipt shows a tax
line only when tax was actually charged. Helvetica has no rupee sign, so
amounts read "Rs. 699.00".
"""

from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.subscriptions.models import PlanPayment

_styles = getSampleStyleSheet()

CHARGE_LABELS = {"pack": "Prepaid credit pack", "domain_service": "Connecting your own domain", "template": "Template", "extra": "Extra", "wallet": "WhatsApp message balance"}


def rs(paise: int) -> str:
    sign = "-" if paise < 0 else ""
    whole, part = divmod(abs(int(paise)), 100)
    return f"{sign}Rs. {whole:,}.{part:02d}"


def build_receipt(payment: PlanPayment, brand_name: str, plan_name: str, refunds: list[tuple[str, int]]) -> bytes:
    out = io.BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=18 * mm,
                            title=f"Receipt {payment.receipt_number}", author="Ecommee")
    rows = [["Description", "Amount"]]
    if payment.kind == "plan":
        rows.append([f"{plan_name} plan, {payment.billing_period} ({payment.period_start:%d %b %Y} to {payment.period_end:%d %b %Y})", rs(payment.subscription_amount)])
    if payment.setup_fee_amount:
        rows.append(["One-time setup fee", rs(payment.setup_fee_amount)])
    if payment.charge_amount:
        rows.append([CHARGE_LABELS.get(payment.kind, "One-time charge"), rs(payment.charge_amount)])
    if payment.tax_amount:
        rows.append(["Tax", rs(payment.tax_amount)])
    rows.append(["Total received", rs(payment.amount)])
    for when, amount in refunds:
        rows.append([f"Refunded on {when}", rs(-amount)])
    table = Table(rows, colWidths=[125 * mm, 45 * mm])
    table.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONT", (0, len(rows) - len(refunds) - 1), (-1, len(rows) - len(refunds) - 1), "Helvetica-Bold"),
        ("LINEABOVE", (0, len(rows) - len(refunds) - 1), (-1, len(rows) - len(refunds) - 1), 0.6, colors.black),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))  # fmt: skip
    method = "Razorpay" if payment.provider == "razorpay" else "Recorded payment"
    story = [
        Paragraph("Ecommee", _styles["Title"]),
        Paragraph("Payment receipt", _styles["Heading2"]),
        Paragraph(f"Receipt no. {escape(payment.receipt_number)}", _styles["Normal"]),
        Paragraph(f"Date {payment.paid_at:%d %b %Y}", _styles["Normal"]),
        Paragraph(f"Received from {escape(brand_name)}", _styles["Normal"]),
        Paragraph(f"Paid by {method}, reference {escape(payment.reference)}", _styles["Normal"]),
        Spacer(1, 8 * mm),
        table,
        Spacer(1, 8 * mm),
    ]
    if payment.kind == "plan":
        story.append(Paragraph("The setup fee is not refundable. If you don't like the preview after your free changes, we refund your first month (or year), as long as your store has not gone live.", _styles["Italic"]))
    doc.build(story)
    return out.getvalue()
