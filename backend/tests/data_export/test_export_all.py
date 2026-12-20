"""The store owner downloads all of the store's data as one Excel workbook."""

from __future__ import annotations

import io

from openpyxl import load_workbook

from tests.catalogue.factories import make_category, make_product

URL = "/api/v1/admin/export/all"


def _book(response):
    return load_workbook(io.BytesIO(response.content), read_only=True)


async def test_the_owner_gets_one_workbook_with_a_sheet_per_kind_of_record(
    client, admin_headers, other_client, other_admin_headers, customer_headers
):
    category = await make_category(client, admin_headers, name="Export Shirts")
    await make_product(client, admin_headers, category["id"], name="Export Linen Shirt")
    other_category = await make_category(other_client, other_admin_headers, name="Acme Things")
    await make_product(other_client, other_admin_headers, other_category["id"], name="Acme Secret Widget")

    response = await client.get(URL, headers=admin_headers)

    assert response.status_code == 200, response.text
    assert response.headers["content-disposition"].startswith('attachment; filename="store-data-')
    book = _book(response)
    assert book.sheetnames == [
        "Orders", "Order items", "Products", "Sizes and variants", "Stock",
        "Categories", "Payments", "Customers", "Reviews",
    ]
    products = [row for row in book["Products"].iter_rows(values_only=True)]
    names = {cell for row in products[1:] for cell in row}
    assert "Export Linen Shirt" in names
    assert "Acme Secret Widget" not in names  # another store's rows never appear


async def test_no_secret_columns_are_written(client, admin_headers, customer_headers):
    book = _book(await client.get(URL, headers=admin_headers))

    for sheet in book.worksheets:
        header = next(sheet.iter_rows(max_row=1, values_only=True), ())
        for title in header:
            assert not any(word in (title or "").lower() for word in ("password", "token", "secret", "hash"))


async def test_customers_sheet_lists_customers_only(client, admin_headers, staff_headers, customer_headers):
    book = _book(await client.get(URL, headers=admin_headers))

    rows = list(book["Customers"].iter_rows(values_only=True))
    header, body = rows[0], rows[1:]
    role = header.index("Role")
    assert body and all(row[role] == "CUSTOMER" for row in body)


async def test_staff_and_customers_cannot_download(client, staff_headers, customer_headers):
    assert (await client.get(URL, headers=staff_headers)).status_code == 403
    assert (await client.get(URL, headers=customer_headers)).status_code == 403
