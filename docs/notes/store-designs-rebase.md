# Store designs: rebasing on top of feat/plans-doc

`feat/plans-doc` (Basic / Pro / Custom per the plans document) deploys first.
The store-designs work (still uncommitted in the main checkout, on top of
`plans/basic-only` @ 1d6aec0) rebases onto it afterwards. Nothing below has
been done yet; this is the list for whoever does it.

## 1. Migration heads

Both lines start from the same revision, so after the rebase Alembic sees two
heads and `alembic upgrade head` refuses to run.

| Line | Revisions |
|---|---|
| plans-doc | `b9e3d5f7a1c2` → `d1e3f5a7b9c1` → `e2f4a6b8c0d2` → `f3a5b7c9d1e3` |
| camaleon-storefront | `f3a5b7c9d1e3` → `a1c3e5f7b9d2` → `b2d4f6a8c0e1` |
| store-designs | `b9e3d5f7a1c2` → `c4d6e8f0a2b3` |

Fix: in `backend/migrations/versions/c4d6e8f0a2b3_store_designs.py`, change

```python
down_revision = "b9e3d5f7a1c2"
```

to

```python
down_revision = "b2d4f6a8c0e1"
```

(Updated 18 Dec: the Camaleon storefront migrations now come after
`f3a5b7c9d1e3`, so store-designs goes after `b2d4f6a8c0e1`, the last of them.)

Nothing else changes. `c4d6e8f0a2b3` only creates the new `store_designs`
table, and none of the plans-doc migrations touch it, so the order doesn't
matter for the data. Then check that there is one head:
`alembic heads` should print only `c4d6e8f0a2b3`. Run `tests/core` for the
`alembic check` test, and do a round trip on a copy of the database
(upgrade → downgrade to `b2d4f6a8c0e1` → upgrade).

## 2. Files changed on both sides

Merge these by hand. Keep both sides' changes.

Console (admin-frontend):
- `src/App.tsx`, `src/routes.ts`, `src/app/admin/serverRoutes.ts`: plans-doc
  added the team console routes (clients, inbox, salespeople, abandoned carts,
  ads tracking, product feed). store-designs adds the design routes. Keep
  both sets.

Backend:
- `app/api/v1.py`: plans-doc added the `lifecycle` and `growth` routers.
- `app/models/registry.py`: plans-doc added `app.lifecycle.models`.
- `tests/brands/test_tenant_isolation.py`: both add tables to the tenant
  table lists. The list must include `store_setups`, `change_requests`,
  `team_notifications` (plans-doc) and `store_designs`.

Storefront:
- `src/app/layout.tsx`: plans-doc renders the paused page (`StorePaused`) and
  `AdsTracking` (Pro only, behind `brand.features.ads`).
- `src/app/(storefront)/layout.tsx`: plans-doc adds `PoweredBy` behind
  `features.poweredByFooter`.
- `src/middleware.ts`: plans-doc turns `?preview=<token>` into the
  `store_preview` cookie and redirects. Keep that branch ahead of any
  design-preview handling, and don't let one swallow the other's query
  parameter.
- `src/components/ecommee/EcommeeHome.tsx` and `Ecommee.module.css`:
  plans-doc rewrote the pricing part of the public page (the `Pricing`
  component with the monthly/yearly toggle, the FAQ, the tagline, and no
  referral paragraph). The wording comes from the plans document: keep it
  as it is, and restyle around it.

The new files on the store-designs side (`app/stores/design.py`,
`features/design/`, `design-template/`, `lib/storefront/design*.ts`,
`EcommeeHome.module.css`) don't overlap.

## 3. Rules the rebased work must keep

- Slyd (demo) and Camaleon must render the same as before. Check with the
  before/after captures.
- Anything new on the storefront goes behind a plan feature.
- Pro-only features must not load on Basic.
