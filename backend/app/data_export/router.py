"""Download everything: the store owner's data as one Excel workbook, a sheet per kind of record.

Every column of each table is written as stored, except secrets (passwords, tokens, keys). Only the
store's own rows are read, and only an admin of the store may download it.
"""

from __future__ import annotations

import io
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.dependencies import AUDITED
from app.auth.dependencies import require_admin
from app.catalogue.models import Category, InventoryItem, Product, ProductVariant
from app.core.database import get_db
from app.orders.models import Order, OrderItem
from app.payments.models import Payment
from app.ratings.models import Review
from app.reports.exports import XLSX_MEDIA_TYPE, heading
from app.users.models import User

router = APIRouter(prefix="/admin/export", tags=["Admin-Data export"], dependencies=AUDITED)

# Sheet title, model, and an extra filter (customers only: never staff or admin accounts).
SHEETS = (
    ("Orders", Order, None),
    ("Order items", OrderItem, None),
    ("Products", Product, None),
    ("Sizes and variants", ProductVariant, None),
    ("Stock", InventoryItem, None),
    ("Categories", Category, None),
    ("Payments", Payment, None),
    ("Customers", User, lambda: User.role == "CUSTOMER"),
    ("Reviews", Review, None),
)

# Never exported, whatever the table: credentials and anything secret.
SECRET = re.compile(r"password|secret|token|hash|totp|api_key|private", re.IGNORECASE)
# Excel refuses cells longer than this.
EXCEL_MAX_CELL = 32_000


def _cell(value):
    if value is None:
        return None
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value
    if isinstance(value, date | bool | int | float | Decimal):
        return value
    text = value if isinstance(value, str) else str(value)
    return text[:EXCEL_MAX_CELL]


async def _rows(
    session: AsyncSession, tenant_id: UUID, model, extra
) -> tuple[list[str], list[list]]:
    columns = [c for c in inspect(model).columns if not SECRET.search(c.key)]
    stmt = select(*columns).where(model.tenant_id == tenant_id)
    if extra is not None:
        stmt = stmt.where(extra())
    if "created_at" in {c.key for c in columns}:
        stmt = stmt.order_by(model.created_at)
    result = await session.execute(stmt)
    return [c.key for c in columns], [[_cell(v) for v in row] for row in result.all()]


@router.get(
    "/all",
    response_class=Response,
    summary="Download all of the store's data as one Excel workbook (a sheet per kind of record)",
)
async def export_all(
    session: AsyncSession = Depends(get_db),
    user: User = Depends(require_admin),
) -> Response:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, model, extra in SHEETS:
        keys, rows = await _rows(session, user.tenant_id, model, extra)
        sheet = workbook.create_sheet(title[:31])
        sheet.append([heading(k) for k in keys])
        for cell in sheet[1]:
            cell.font = Font(bold=True)
        for row in rows:
            sheet.append(row)
        sheet.freeze_panes = "A2"
        for index, key in enumerate(keys, start=1):
            width = min(40, max(12, len(heading(key)) + 2))
            sheet.column_dimensions[get_column_letter(index)].width = width
    buffer = io.BytesIO()
    workbook.save(buffer)
    stamp = datetime.now(UTC).strftime("%Y-%m-%d")
    return Response(
        content=buffer.getvalue(),
        media_type=XLSX_MEDIA_TYPE,
        headers={
            "Content-Disposition": f'attachment; filename="store-data-{stamp}.xlsx"',
            "Cache-Control": "private, no-store",
        },
    )
