"""Production data steps for the Camaleon storefront deploy (2026-12).

Run inside the api service:  PHASE=<hsn|camaleon> MODE=<dry|apply|undo> python prod_data.py
(the data file and logos are embedded by build.py).

- MODE=dry   (default) does everything in one transaction, prints before/after, then ROLLS BACK.
- MODE=apply does the same and COMMITS. It refuses to run twice (looks for its own audit row).
- MODE=undo  puts back what the last apply changed, from the snapshot it saved in its audit row.

PHASE=hsn       Slyd (demo) HSN codes, as approved on 2026-12-18. Run BEFORE the push:
                the new code refuses checkout of GST items without HSN.
PHASE=slydgst   Slyd (demo) GST switch off (2026-12-19: no GST on Basic; replaces hsn). BEFORE the push.
PHASE=camaleon  Camaleon content. Run AFTER the deploy (needs the new columns):
                GST off, real logo + icon, 4 info pages (old 'shipping'/'returns' pages to DRAFT),
                9 FAQs, contact email, Facebook link, promo bar, checkout box,
                the 2 dummy products made ACTIVE with sizes and placeholder prices, stock 0.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import sys
import uuid
from datetime import datetime

from sqlalchemy import text

DEMO = os.environ.get("DEMO_ID", "5b19f5ec-4cd9-407a-ada0-96a34141c10f")
CAM = os.environ.get("CAM_ID", "fc048d64-5900-43b4-b83b-7b503b62264d")
HSN = {  # approved 2026-12-18; GST rates unchanged
    "cocoa-stripe-loop-shirt": "620630",
    "lemon-stripe-loop-shirt": "620630",
    "madder-check-smock-top": "620630",
    "moss-stripe-oversized-shirt": "620630",
    "olive-check-shirt-dress": "620442",
}
DATA = json.loads(base64.b64decode("__DATA__"))
LOGO = base64.b64decode("__LOGO__")
ICON = base64.b64decode("__ICON__")
ACTOR = "deploy-script@ecommee.online"

PHASE = os.environ.get("PHASE", "")
MODE = os.environ.get("MODE", "dry")


def j(v) -> str:
    return json.dumps(v, default=str, ensure_ascii=False)


async def rows(s, q, **kw):
    return [dict(r) for r in (await s.execute(text(q), kw)).mappings().all()]


async def one(s, q, **kw):
    r = await rows(s, q, **kw)
    return r[0] if r else None


async def audit(s, tenant, action, summary, changes):
    await s.execute(
        text(
            "INSERT INTO platform_audit_events (id, actor_email, action, entity_type, entity_id, tenant_id, summary, changes, created_at)"
            " VALUES (:id, :a, :act, 'store', :e, CAST(:t AS uuid), :sum, CAST(:ch AS jsonb), now())"
        ),
        dict(id=uuid.uuid4(), a=ACTOR, act=action, e=str(tenant), t=str(tenant), sum=summary, ch=j(changes)),
    )


async def last_apply(s, action):
    return await one(
        s, "SELECT id, changes, created_at FROM platform_audit_events WHERE action=:a ORDER BY created_at DESC LIMIT 1", a=action
    )


# ------------------------------------------------------------------ hsn


async def hsn(s):
    before = await rows(
        s, "SELECT id, slug, hsn_code, gst_rate FROM products WHERE tenant_id=:t ORDER BY slug", t=DEMO
    )
    print("BEFORE", j(before))
    found = {r["slug"] for r in before}
    missing = set(HSN) - found
    if missing:
        sys.exit(f"STOP: demo products not found: {missing}")
    for slug, code in HSN.items():
        await s.execute(
            text("UPDATE products SET hsn_code=:c, updated_at=now() WHERE tenant_id=:t AND slug=:s"), dict(c=code, t=DEMO, s=slug)
        )
    after = await rows(s, "SELECT slug, hsn_code, gst_rate FROM products WHERE tenant_id=:t ORDER BY slug", t=DEMO)
    print("AFTER ", j(after))
    return {"before": [{"id": r["id"], "hsn_code": r["hsn_code"]} for r in before]}


async def hsn_undo(s, ch):
    for r in ch["before"]:
        await s.execute(text("UPDATE products SET hsn_code=:c, updated_at=now() WHERE id=:i AND tenant_id=:t"), dict(c=r["hsn_code"], i=r["id"], t=DEMO))
    print("restored", len(ch["before"]), "products")


# ------------------------------------------------------------------ slydgst
# 2026-12-19 user decision: no GST on Basic. Slyd (demo) is on Basic, so its GST switch goes off
# instead of writing HSN codes. Run BEFORE the push (the new code refuses GST items without HSN).


async def slydgst(s):
    before = await one(s, "SELECT gst_enabled FROM gst_settings WHERE tenant_id=:t", t=DEMO)
    print("BEFORE", j(before))
    if before is None:
        sys.exit("STOP: demo has no gst_settings row")
    await s.execute(text("UPDATE gst_settings SET gst_enabled=false, updated_at=now() WHERE tenant_id=:t"), dict(t=DEMO))
    print("AFTER ", j(await one(s, "SELECT gst_enabled FROM gst_settings WHERE tenant_id=:t", t=DEMO)))
    return {"before": before}


async def slydgst_undo(s, ch):
    await s.execute(text("UPDATE gst_settings SET gst_enabled=:g, updated_at=now() WHERE tenant_id=:t"), dict(g=ch["before"]["gst_enabled"], t=DEMO))
    print("restored demo gst_enabled =", ch["before"]["gst_enabled"])


# ------------------------------------------------------------------ camaleon


async def camaleon(s):
    t = CAM
    ins: dict[str, list] = {k: [] for k in ("cms_pages", "cms_faq_categories", "cms_faqs", "product_options", "product_variants", "product_variant_options", "inventory_items")}
    store = await one(s, "SELECT subdomain, name, logo_url, favicon_url, design_managed FROM stores WHERE tenant_id=:t", t=t)
    if not store or store["subdomain"] != "camaleonpayyans":
        sys.exit(f"STOP: unexpected store {store}")
    site = await one(s, "SELECT id, announcement_messages, checkout_promises, contact_email, social_links FROM cms_site_settings WHERE tenant_id=:t", t=t)
    gst = await one(s, "SELECT gst_enabled FROM gst_settings WHERE tenant_id=:t", t=t)
    pages = await rows(s, "SELECT id, slug, title, page_type, body, seo_title, seo_description, status, published_at FROM cms_pages WHERE tenant_id=:t", t=t)
    prods = await rows(s, "SELECT id, slug, description, short_description, status, gender, sleeve, country_of_origin, category_id FROM products WHERE tenant_id=:t", t=t)
    nfaq = (await one(s, "SELECT count(*) n FROM cms_faqs WHERE tenant_id=:t", t=t))["n"]
    nvar = (await one(s, "SELECT count(*) n FROM product_variants WHERE tenant_id=:t", t=t))["n"]
    if nfaq or nvar:
        sys.exit(f"STOP: Camaleon already has {nfaq} FAQs / {nvar} variants; this script only fills empty ones")
    before = {"store": store, "site": site, "gst": gst, "pages": pages, "products": prods}
    print("BEFORE", j({**before, "pages": [(p["slug"], p["status"]) for p in pages]}))

    # 1. GST off
    await s.execute(text("UPDATE gst_settings SET gst_enabled=false, updated_at=now() WHERE tenant_id=:t"), dict(t=t))

    # 2. Real logo + square icon (uploaded only on apply)
    if MODE == "apply":
        from app.core.storage import get_storage, upload_key

        logo_url = await get_storage().save(LOGO, key=upload_key(uuid.UUID(t), ".png"), content_type="image/png")
        icon_url = await get_storage().save(ICON, key=upload_key(uuid.UUID(t), ".png"), content_type="image/png")
    else:
        logo_url, icon_url = "(dry run: new logo url)", "(dry run: new icon url)"
    await s.execute(text("UPDATE stores SET logo_url=:l, favicon_url=:f, updated_at=now() WHERE tenant_id=:t"), dict(l=logo_url, f=icon_url, t=t))

    # 3. Info pages: upsert the 4 the storefront reads; old onboarding slugs to DRAFT
    have = {p["slug"]: p for p in pages}
    for p in DATA["pages"]:
        if p["slug"] in have:
            await s.execute(
                text("UPDATE cms_pages SET title=:ti, page_type=:pt, body=:b, seo_title=:st, seo_description=:sd, status='PUBLISHED',"
                     " published_at=coalesce(published_at, now()), updated_at=now() WHERE tenant_id=:t AND slug=:sl"),
                dict(ti=p["title"], pt=p["page_type"], b=p["body"], st=p["seo_title"], sd=p["seo_description"], t=t, sl=p["slug"]),
            )  # fmt: skip
        else:
            i = uuid.uuid4()
            ins["cms_pages"].append(str(i))
            await s.execute(
                text("INSERT INTO cms_pages (id, tenant_id, slug, title, page_type, body, seo_title, seo_description, status, published_at, created_at, updated_at)"
                     " VALUES (:i, :t, :sl, :ti, :pt, :b, :st, :sd, 'PUBLISHED', now(), now(), now())"),
                dict(i=i, t=t, sl=p["slug"], ti=p["title"], pt=p["page_type"], b=p["body"], st=p["seo_title"], sd=p["seo_description"]),
            )  # fmt: skip
    for slug in ("shipping", "returns"):
        if slug in have:
            await s.execute(text("UPDATE cms_pages SET status='DRAFT', updated_at=now() WHERE tenant_id=:t AND slug=:sl"), dict(t=t, sl=slug))

    # 4. FAQs
    cat_ids = {}
    for c in DATA["faq_categories"]:
        i = uuid.uuid4()
        cat_ids[c["id"]] = i
        ins["cms_faq_categories"].append(str(i))
        await s.execute(
            text("INSERT INTO cms_faq_categories (id, tenant_id, name, position, is_active, created_at, updated_at) VALUES (:i, :t, :n, :p, :a, now(), now())"),
            dict(i=i, t=t, n=c["name"], p=c["position"], a=c["is_active"]),
        )
    for f in DATA["faqs"]:
        i = uuid.uuid4()
        ins["cms_faqs"].append(str(i))
        await s.execute(
            text("INSERT INTO cms_faqs (id, tenant_id, category_id, question, answer, position, status, published_at, created_at, updated_at)"
                 " VALUES (:i, :t, :c, :q, :a, :p, :st, now(), now(), now())"),
            dict(i=i, t=t, c=cat_ids[f["category_id"]], q=f["question"], a=f["answer"], p=f["position"], st=f["status"]),
        )  # fmt: skip

    # 5. Site settings: promo bar, checkout box, email, social links
    st = DATA["site"]
    await s.execute(
        text("UPDATE cms_site_settings SET announcement_messages=CAST(:am AS jsonb), checkout_promises=CAST(:cp AS jsonb), contact_email=:e,"
             " social_links=CAST(:sl AS jsonb), updated_at=now() WHERE tenant_id=:t"),
        dict(am=j(st["announcement_messages"]), cp=j(st["checkout_promises"]), e=st["contact_email"], sl=j(st["social_links"]), t=t),
    )  # fmt: skip

    # 6. The 2 dummy products: details, ACTIVE, sizes with placeholder prices, stock 0
    by_slug = {p["slug"]: p for p in prods}
    for p in DATA["products"]:
        if p["slug"] not in by_slug:
            sys.exit(f"STOP: product {p['slug']} not on production")
        pid = by_slug[p["slug"]]["id"]
        cat = await one(s, "SELECT id FROM categories WHERE tenant_id=:t AND name=:n", t=t, n=p["category"])
        if not cat:
            sys.exit(f"STOP: category {p['category']} not on production")
        await s.execute(
            text("UPDATE products SET description=:d, short_description=:sd, gender=:g, sleeve=:sv, country_of_origin=:co, category_id=:c,"
                 " status='ACTIVE', updated_at=now() WHERE id=:i AND tenant_id=:t"),
            dict(d=p["description"], sd=p["short_description"], g=p["gender"], sv=p["sleeve"], co=p["country_of_origin"], c=cat["id"], i=pid, t=t),
        )  # fmt: skip
        opt_ids = {}
        for o in p["options"]:
            i = uuid.uuid4()
            opt_ids[o["name"]] = i
            ins["product_options"].append(str(i))
            await s.execute(
                text("INSERT INTO product_options (id, tenant_id, product_id, name, position, created_at, updated_at) VALUES (:i, :t, :p, :n, :pos, now(), now())"),
                dict(i=i, t=t, p=pid, n=o["name"], pos=o["position"]),
            )
        for v in p["variants"]:
            vid = uuid.uuid4()
            ins["product_variants"].append(str(vid))
            await s.execute(
                text("INSERT INTO product_variants (id, tenant_id, product_id, sku, name, price, status, created_at, updated_at)"
                     " VALUES (:i, :t, :p, :sku, :n, :pr, :st, now(), now())"),
                dict(i=vid, t=t, p=pid, sku=v["sku"], n=v["name"], pr=v["price"], st=v["status"]),
            )  # fmt: skip
            i = uuid.uuid4()
            ins["product_variant_options"].append(str(i))
            await s.execute(
                text("INSERT INTO product_variant_options (id, tenant_id, variant_id, option_id, value, created_at, updated_at) VALUES (:i, :t, :v, :o, :val, now(), now())"),
                dict(i=i, t=t, v=vid, o=opt_ids[v["option_name"]], val=v["value"]),
            )
            i = uuid.uuid4()
            ins["inventory_items"].append(str(i))
            await s.execute(
                text("INSERT INTO inventory_items (id, tenant_id, variant_id, available_quantity, reserved_quantity, low_stock_threshold, created_at, updated_at)"
                     " VALUES (:i, :t, :v, 0, 0, 0, now(), now())"),
                dict(i=i, t=t, v=vid),
            )  # fmt: skip

    # After
    print("AFTER store", j(await one(s, "SELECT name, logo_url, favicon_url, design_managed FROM stores WHERE tenant_id=:t", t=t)))
    print("AFTER gst", j(await one(s, "SELECT gst_enabled FROM gst_settings WHERE tenant_id=:t", t=t)))
    print("AFTER pages", j(await rows(s, "SELECT slug, status, length(body) len FROM cms_pages WHERE tenant_id=:t ORDER BY slug", t=t)))
    print("AFTER faqs", (await one(s, "SELECT count(*) n FROM cms_faqs WHERE tenant_id=:t", t=t))["n"])
    print("AFTER site", j(await one(s, "SELECT contact_email, social_links, jsonb_array_length(announcement_messages) promo, jsonb_array_length(checkout_promises) box FROM cms_site_settings WHERE tenant_id=:t", t=t)))
    print("AFTER products", j(await rows(s,
        "SELECT p.slug, p.status, c.name category, count(v.id) sizes, min(v.price) price, coalesce(sum(i.available_quantity),0) stock"
        " FROM products p JOIN categories c ON c.id=p.category_id LEFT JOIN product_variants v ON v.product_id=p.id"
        " LEFT JOIN inventory_items i ON i.variant_id=v.id WHERE p.tenant_id=:t GROUP BY 1,2,3 ORDER BY 1", t=t)))  # fmt: skip
    return {"before": before, "inserted": ins}


async def camaleon_undo(s, ch):
    t, b, ins = CAM, ch["before"], ch["inserted"]
    for table in ("inventory_items", "product_variant_options", "product_variants", "product_options", "cms_faqs", "cms_faq_categories", "cms_pages"):
        if ins[table]:
            await s.execute(text(f"DELETE FROM {table} WHERE tenant_id=:t AND id = ANY(CAST(:ids AS uuid[]))"), dict(t=t, ids=ins[table]))
    for p in b["pages"]:
        await s.execute(
            text("UPDATE cms_pages SET title=:ti, page_type=:pt, body=:bo, seo_title=:st, seo_description=:sd, status=:s, published_at=:pa, updated_at=now() WHERE id=CAST(:i AS uuid)"),
            dict(ti=p["title"], pt=p["page_type"], bo=p["body"], st=p["seo_title"], sd=p["seo_description"], s=p["status"], pa=datetime.fromisoformat(p["published_at"]) if p["published_at"] else None, i=p["id"]),
        )
    for p in b["products"]:
        await s.execute(
            text("UPDATE products SET description=:d, short_description=:sd, status=:s, gender=:g, sleeve=:sv, country_of_origin=:co, category_id=:c, updated_at=now() WHERE id=:i"),
            dict(d=p["description"], sd=p["short_description"], s=p["status"], g=p["gender"], sv=p["sleeve"], co=p["country_of_origin"], c=p["category_id"], i=p["id"]),
        )
    site = b["site"]
    await s.execute(
        text("UPDATE cms_site_settings SET announcement_messages=CAST(:am AS jsonb), checkout_promises=CAST(:cp AS jsonb), contact_email=:e, social_links=CAST(:sl AS jsonb), updated_at=now() WHERE tenant_id=:t"),
        dict(am=j(site["announcement_messages"]) if site["announcement_messages"] is not None else None,
             cp=j(site["checkout_promises"]) if site["checkout_promises"] is not None else None,
             e=site["contact_email"], sl=j(site["social_links"]), t=t),
    )  # fmt: skip
    await s.execute(text("UPDATE stores SET logo_url=:l, favicon_url=:f, updated_at=now() WHERE tenant_id=:t"), dict(l=b["store"]["logo_url"], f=b["store"]["favicon_url"], t=t))
    await s.execute(text("UPDATE gst_settings SET gst_enabled=:g, updated_at=now() WHERE tenant_id=:t"), dict(g=b["gst"]["gst_enabled"], t=t))
    print("restored Camaleon to the snapshot")


# ------------------------------------------------------------------ main

PHASES = {"hsn": (hsn, hsn_undo), "slydgst": (slydgst, slydgst_undo), "camaleon": (camaleon, camaleon_undo)}


async def main():
    from app.core.database import AsyncSessionLocal

    if PHASE not in PHASES or MODE not in ("dry", "apply", "undo"):
        sys.exit("PHASE=hsn|slydgst|camaleon MODE=dry|apply|undo")
    action = f"deploy_data.{PHASE}"
    tenant = CAM if PHASE == "camaleon" else DEMO
    step, undo = PHASES[PHASE]
    async with AsyncSessionLocal() as s:
        prev = await last_apply(s, action)
        if MODE == "undo":
            if not prev:
                sys.exit("nothing to undo")
            await undo(s, prev["changes"])
            await s.execute(text("DELETE FROM platform_audit_events WHERE id=:i"), dict(i=prev["id"]))
            await audit(s, tenant, f"{action}.undo", f"Undid {action} from {prev['created_at']}", {})
            await s.commit()
            print("UNDONE")
            return
        if prev and MODE == "apply":
            sys.exit(f"STOP: {action} already applied at {prev['created_at']}")
        changes = await step(s)
        await audit(s, tenant, action, f"Deploy data step {PHASE}", changes)
        if MODE == "apply":
            await s.commit()
            print("COMMITTED")
        else:
            await s.rollback()
            print("DRY RUN: rolled back, nothing changed")


asyncio.run(main())
