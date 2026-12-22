# Multi-brand platform: audit, architecture and progress

This document tracks the evolution of the Ecomme store into a multi-brand AI
fashion commerce platform. It starts with the audit of the existing code
(Phase 1), records the decisions taken, and describes what each finished phase
added. Phases not marked done have not been built yet.

| Phase | Scope | Status |
|---|---|---|
| 1 | Audit of the existing code | Done |
| 2 | Multi-tenant database foundation | Done |
| 3 | Brand registration and membership | Done (API; dashboard UI not yet) |
| 4 | Tenant authorization and security tests | Done |
| 5 | Product management on S3 (MinIO locally) | Done (API; admin UI still uploads through the API, which now writes to S3) |
| 6 | Store configuration and resolution | Partly: API and host resolution done, `GET /storefront/resolve` and frontend not yet |
| 7–15 | Character library, FASHN, Celery, AI Studio, lookbooks, storefronts, checkout, credits, E2E | Not started |

---

## 1. Audit of the existing code (Phase 1)

### Existing architecture

- **Backend:** FastAPI modular monolith (`backend/app/<module>/{models,schemas,repository,service,router}.py`),
  SQLAlchemy 2 async on asyncpg, Pydantic v2, Alembic (49 revisions before this work),
  Redis for caching and rate limits. Uniform `ApiResponse` envelope and typed error codes
  (`app/core/error_codes.py`).
- **Multi-tenancy already existed.** A `Tenant` is one store. 53 of 56 tables carry
  `tenant_id`, with 58 composite foreign keys (`(tenant_id, x_id) → (tenant_id, id)`) so a
  row can only point at rows of the same tenant. The tenant is resolved from the request
  hostname (`tenant_domains`). The test suite (1,492 tests) already checks one tenant
  against another ("Zeen" and "Acme" fixtures). Row-level security is not enabled.
- **Users are per tenant.** Every `users` row (customer, staff or admin) belongs to one
  tenant; tokens carry `tenant_id` and must match the host. A person in two stores has two
  logins. Admin permissions are a fixed enum (`app/auth/permissions.py`).
- **Commerce:** catalogue (products, options, variants, inventory and movements, images),
  cart, checkout with idempotency keys, orders with price/name snapshots on order items,
  Razorpay payments (platform-wide keys), COD, coupons, GST pricing, Shiprocket shipments,
  returns, reviews, wishlists, CMS, reports, audit log.
- **Storage:** `app/core/storage.py` has a `Storage` protocol with one implementation,
  local disk served at `/media`. Uploads go through the API (no presigned URLs).
- **Background work:** no task queue. Two loop containers run commands every few minutes
  (order expiry, shipment sync).
- **Frontends:** `storefront-frontend` (Next.js 15, App Router) and `admin-frontend`
  (React 19 + Vite + React Router, Vitest tests).
- **Infrastructure:** Docker Compose with Postgres 16, Redis 7, the API and the two loop
  workers. No Nginx.

### Reusable as is
Tenant isolation and composite keys; the catalogue, cart, checkout, order, payment and
inventory modules; the permission system; the response and error conventions; the rate
limiter; the storage seam; the test harness (throwaway Postgres and Redis per run).

### Missing
Platform-level identity (one person, many brands); brand membership and roles; a store
entity with publication and subdomain; custom domain verification; platform
administration; object storage with presigned uploads; a task queue; the virtual
character library; AI generation; lookbooks; subscription plans and credit accounting.

### Decisions

1. **A brand is the existing `Tenant`.** No parallel `brands` table: every brand-owned
   table already keys on `tenant_id`, and duplicating it would split the isolation model.
2. **Merchant logins are platform-wide; shopper logins stay per brand.** Chosen with the
   owner (2026-11-06). A `merchant_accounts` row is the person; `brand_members` links it to
   each brand and to that brand's own ADMIN/STAFF `users` row. Customers of one brand stay
   unknown to every other brand.
3. **No change to the existing admin API.** A merchant exchanges the platform session for
   a short-lived *brand token*, which is an ordinary access token for the brand's user row
   plus a membership id. Every existing admin endpoint, permission check, audit entry and
   CMS authorship works unchanged.
4. **MinIO locally for S3** (chosen with the owner). Same API as S3, so presigned uploads
   and private buckets run for real in development.
5. **Row-level security deferred.** Isolation is enforced by tenant-scoped queries and
   composite keys today; RLS needs a per-transaction `SET app.tenant_id` across every
   session and a non-owner database role. It is planned as defence in depth, not as the
   primary control.

### Migration risks and how they were handled
- *Existing logins:* backfilled into merchant accounts with the same password hash, so
  people sign in to the platform with the password they already use. The per-store admin
  login keeps working.
- *Existing store going offline:* every existing tenant gets a store that is already
  published; existing domains are marked verified.
- *Staff phone rule:* `users.phone_is_e164` required a phone for staff. It is relaxed to
  "absent, or valid E.164" for members who sign in by email. Downgrade restores the strict
  rule as `NOT VALID`, so no rows are deleted.
- Tested against a copy of the development database: upgrade, `alembic check`, downgrade
  (users and orders intact), upgrade again.

---

## 2. Data model added in Phases 2–3

```
merchant_accounts (platform-wide person)
  id, email (unique, lowercase), name, phone, password_hash, status, is_platform_admin, last_login_at
merchant_refresh_tokens
  id, account_id → merchant_accounts, token_hash (unique), expires_at, revoked_at, replaced_at

tenants (= brands)  + status, description, logo_url, contact_email, phone,
                      owner_account_id → merchant_accounts, suspended_at, suspension_reason
brand_members
  id, tenant_id → tenants, account_id → merchant_accounts,
  (tenant_id, user_id) → users(tenant_id, id)       -- the member's ADMIN/STAFF row, same brand
  role  OWNER | ADMIN | PRODUCT_MANAGER | ORDER_MANAGER | CUSTOM
  status ACTIVE | REMOVED
  unique (tenant_id, account_id), unique (tenant_id, user_id), one active OWNER per brand
stores
  id, tenant_id (unique: one store per brand), name, subdomain (unique, DNS label),
  theme (= the published template), logo_url, favicon_url, primary_color, secondary_color, published, published_at
store_themes  (one per brand)  template, published (JSON), published_version, published_at,
  draft (JSON, nullable), draft_updated_at, draft_updated_by_user_id
store_theme_versions  (tenant_id, version) unique; template, document (JSON), source
  migration | created | publish | template; never changed after it is written
tenant_domains (= store domains)  + verified_at, is_primary (one per brand), verification_token
```

Role → existing admin access (`app/brands/constants.py`):

| Membership role | `users.role` | Permissions |
|---|---|---|
| OWNER, ADMIN | ADMIN | everything |
| PRODUCT_MANAGER | STAFF | catalogue, CMS, reviews, coupons (view), dashboard |
| ORDER_MANAGER | STAFF | orders, customers, payments, catalogue (view), dashboard |
| CUSTOM | STAFF | whatever was set on the staff screen (migrated staff) |

Only OWNER and ADMIN manage the brand profile, members, store and domains.

## 3. How a request finds its brand

`app/tenants/resolver.py`, in order:

1. **Brand token.** An access token with a membership claim (`mbr`). The membership, its
   account and its brand are loaded on every request and must all be active, and the
   token's user and brand must match the membership. Removing a member or suspending a
   brand takes effect on the next request, not at token expiry. A brand id supplied by the
   client is never used.
2. **Hostname.** A verified domain in `tenant_domains`, or `<subdomain>.<PLATFORM_ROOT_DOMAIN>`.
   An unpublished store is only reachable with a staff token of that same brand.
3. **Development only:** `localhost` and loopback addresses fall back to the seed tenant.

Token types are separate: a platform session (`merchant_access`) is refused by every
brand endpoint, and a brand token is refused by the platform endpoints.

## 4. API added

All under `/api/v1`, using the existing response envelope.

| Method | Path | Who | What |
|---|---|---|---|
| POST | `/platform/auth/register` | anyone | Create a merchant account, returns a platform session |
| POST | `/platform/auth/login` | anyone | Sign in (rate-limited per IP and email) |
| POST | `/platform/auth/refresh` | session | Rotate the refresh token; reuse revokes the family |
| POST | `/platform/auth/logout` | session | Revoke a refresh token |
| GET | `/platform/auth/me` | session | The signed-in account |
| POST | `/brands/register` | session | Create brand + owner membership + admin row + store + default settings, one transaction; returns a brand token |
| GET | `/brands/me` | session | Brands the account belongs to |
| GET / PUT | `/brands/{brand_id}` | member / owner-admin | Brand profile |
| POST | `/brands/{brand_id}/switch` | member | A brand token for that brand |
| GET / POST | `/brands/{brand_id}/members` | member / owner-admin | List, or add an existing account with a role |
| PATCH | `/brands/{brand_id}/members/{member_id}` | owner-admin | Change role or remove (owner cannot be changed) |
| GET / PUT | `/brand/store` | brand token, owner-admin | Store settings |
| POST | `/brand/store/publish` | brand token, owner-admin | Publish or unpublish |
| GET / POST | `/brand/domains` | brand token, owner-admin | Custom domains (added unverified) |
| DELETE | `/brand/domains/{domain_id}` | brand token, owner-admin | Remove a domain |
| GET | `/platform/admin/brands` | platform admin | All brands, searchable, paginated |
| POST | `/platform/admin/brands/{id}/suspend` / `activate` | platform admin | Suspend or reinstate |
| POST | `/platform/admin/domains/{id}/verify` | platform admin | Approve a custom domain |

A brand the account is not a member of answers 404, the same as one that does not exist.

## 5. Running it

```bash
# Apply the migration (back up first in any shared environment)
docker compose exec api python -m alembic upgrade head

# Make someone a platform administrator (no API can do this)
docker compose exec api python -m app.commands.platform_admin grant you@example.com

# Tests
backend/scripts/test.sh tests/brands          # platform, brands, isolation, stores
backend/scripts/test.sh                       # everything
```

New settings (`.env`): `PLATFORM_ROOT_DOMAIN` (default `localhost`, so stores answer at
`<subdomain>.localhost`), `STOREFRONT_URL_TEMPLATE`, `MERCHANT_ACCESS_TOKEN_EXPIRE_MINUTES`,
`MERCHANT_REFRESH_TOKEN_EXPIRE_DAYS`, `BRAND_TOKEN_EXPIRE_MINUTES`.

## 6. File storage (Phase 5)

`app/core/storage.py` picks the backend from `STORAGE_BACKEND`:

- `local` (the old behaviour): files on the API's disk, served at `/media`.
- `s3`: an S3 bucket. In development that is the `minio` compose service
  (`bitnamilegacy/minio:2025.5.24`; MinIO stopped publishing images on Docker Hub, and this
  is the Bitnami build of the same server). API on `localhost:59000`, console on
  `localhost:59001`. Data in the `tws_ec2_minio_data` volume.

Bucket layout and access:

| Key | Who can read it |
|---|---|
| `<tenant_id>/<hex>.<ext>` | anyone (validated images; `Cache-Control: immutable`) |
| `pending/<tenant_id>/<hex>` | nobody but the API; deleted after 1 day by a lifecycle rule |

The bucket, its policy and the lifecycle rule are created at API startup when
`S3_CREATE_BUCKET=true` (`S3Storage.ensure_bucket`, idempotent). In production create them
once and leave the flag off.

### Direct (presigned) uploads

```
1. POST /catalogue/images/presign  {content_type, size_bytes}
      -> {upload_id, url, fields, expires_at, max_bytes}
2. Browser: POST multipart to `url` with every entry of `fields`, then the file as `file`
3. POST /catalogue/images/complete {upload_id}                       -> {url}
   or POST /catalogue/products/{id}/images/complete {upload_id, alt_text, sort_order, is_primary}
```

- The presigned POST policy fixes the exact key, the content type and a size of
  1..`MAX_UPLOAD_BYTES`, and expires after `S3_PRESIGN_EXPIRE_SECONDS` (default 10 min).
  Changing the key or type is refused by storage itself (tested).
- Nothing the browser sent is trusted. Completion reads the object back, decodes it with
  Pillow (same checks as the API upload: real JPEG/PNG/WebP, pixel limit), names it after
  its real format, copies it to a public key and deletes the pending object. A non-image
  is deleted and answers 400.
- `upload_id` must be a pending key of the caller's own brand; anything else, including
  another brand's id, answers 404. Completing twice answers 404 the second time; two at
  once write the same final key, so they cannot create two objects.
- Needs `CATALOGUE_MANAGE`; presign is limited to 120 per minute per user.
- With `STORAGE_BACKEND=local` presign answers 409 and points to `/catalogue/images/upload`.

The existing multipart endpoints (`/catalogue/images/upload`,
`/products/{id}/images/upload`, CMS and review photos) are unchanged for callers and now
store into whichever backend is configured. Storage being unreachable answers 503.

Settings: `STORAGE_BACKEND`, `S3_BUCKET`, `S3_REGION`, `S3_ACCESS_KEY_ID`,
`S3_SECRET_ACCESS_KEY`, `S3_ENDPOINT_URL` (how the API reaches storage; unset = AWS),
`S3_PRESIGN_ENDPOINT_URL` (how a browser reaches it; used for signing and image URLs),
`S3_PUBLIC_BASE_URL` (optional CDN), `S3_PRESIGN_EXPIRE_SECONDS`,
`S3_PENDING_RETENTION_DAYS`, `S3_CREATE_BUCKET`. Moving to AWS is a settings change: unset
the two endpoint URLs and supply real keys.

Tests: `backend/scripts/test.sh` starts a throwaway MinIO next to Postgres and Redis;
`tests/catalogue/test_presigned_uploads.py` runs against it (skipped if the image is absent).

## 7. Known limitations so far

- Images uploaded before the switch keep their `/media/...` URLs, still served by the API
  from the `tws_ec2_uploads_data` volume. They have not been copied into the bucket.
- The admin frontend still uploads through the API; switching it to presigned uploads is
  frontend work for a later phase.
- Removing a product image does not delete its file from storage (it did not before
  either); orphaned files need a sweep job once Celery exists.

- Adding a member needs the person to have signed up already; there are no email invitations.
- Custom domains are verified by a platform admin; the TXT record is generated but not
  checked automatically.
- One store per brand (enforced by a unique constraint, liftable later).
- Row-level security is not enabled (see decision 5).
- The existing per-store admin login (`/admin/auth/login` on a store's host) still works for
  logins that predate memberships. It does not see memberships, so it is a compatibility
  path, not the recommended one.

## 8. Plans and what they include

Source of truth: `backend/app/subscriptions/constants.py` (`DEFAULT_PLANS`, `Feature`, `Limit`);
operators edit prices, limits and features in the operator console (Plans), and a Custom
brand's quote in its Custom terms. Prices are integer paise, final while the plan tax
setting is 0%. Yearly = 10 × monthly. A ₹500 setup fee is charged once, with the first payment.

**Since 22 Dec 2026** (migration `b3d5f7a9c1e4`): Basic ₹699 / ₹7,699 a year, 100 products; Pro ₹1,499 /
₹16,499 a year, 1,000 products; ₹500 setup on both; Growth is retired. The table below is the 8 Dec 2026 launch.

| | Basic | Growth | Pro | Custom |
|---|---|---|---|---|
| Monthly | ₹699 | ₹1,499 | ₹2,999 | Quoted |
| Yearly (10 × monthly) | ₹6,990 | ₹14,990 | ₹29,990 | Quoted |
| Setup fee (once, with the first payment) | ₹500 | ₹500 | ₹500 | Quoted |
| Products (hard limit) | 50 | 500 | 5,000 | Per deal |
| Orders a month (**soft** limit) | 100 | 1,000 | Unlimited | Per deal |
| Staff logins | 1 | 3 | 10 | Per deal |
| WhatsApp/SMS messages a month | 0 | 500 | 2,000 | Per deal |
| Templates | Classic only | All | All + advanced sections (video, size chart) | Bespoke |
| Theme editor | No: logo, colours, banners, announcement bar, WhatsApp number | Yes | Yes + custom CSS | Yes |
| Own domain | No (subdomain only) | Yes | Yes | Yes |
| Lookbooks (published) | 2 | 10 | Unlimited | Per deal |
| Priority support | No | No | Yes | Yes |

Catalogue as of migration `d0f2a4b6c8e1` (2026-12-08 launch spec).

**The order limit is soft** (`Limit.ORDERS`, column `monthly_order_limit`, `SOFT_LIMITS`): a
shopper's order is never refused because of it. `app/subscriptions/order_limit.py` counts the
calendar month's orders (UTC month; online orders count once paid). Over the limit, the order is
accepted, the owner gets one email that month (outbox dedupe key `order-limit:<brand>:<YYYY-MM>`)
and `GET /brand/billing` returns `order_limit` (used, limit, upgrade plan), which the console
shows as a banner on every screen. `check_limit` refuses to be called with a soft limit.

**Plan refunds: 7 days.** The subscription part of a plan payment is refundable within 7 days
of payment (`payments.REFUND_WINDOW`); the setup fee is not refundable. A later refund needs an
operator's explicit `outside_window` and is flagged in the audit log.

Feature keys added for this: `theme_templates_all`, `theme_editor` (Growth and above),
`theme_advanced_sections`, `theme_custom_css`, `priority_support` (Pro and above).
`custom_domains` moved from every plan to Growth and above.

**Since 22 Dec 2026** (migration `c5e7a9b1d3f6`): coupons are on Basic and Pro. Store Meta Pixel / Google
Analytics and lookbooks are removed from every plan (`NEVER_FEATURES`): their screens, API and store code
are gone, and the saved IDs (`stores`) and looks (`looks`, `look_items`) stay in the database, unread. A
design saved with a `lookbook` section still opens and draws nothing. The product feed and email campaigns are extras, hidden
everywhere while `FEATURE_PAID_EXTRAS` is off (the default) until they can be billed. Only video and size chart are Pro-only sections.

**Enforcement is on the server** (`require_feature` / `check_limit`, error `FEATURE_NOT_IN_PLAN`
or `PLAN_LIMIT_REACHED` with the cheapest plan that allows it). The console reads the brand's
effective features from `GET /brand/billing` (`effective_plan.features`) only to explain locks
ahead of time.

**Downgrades never break a live store.**
- Theme: a store keeps the template it has. `PUT /brand/store` may keep it or switch to
  Classic; switching to any other template needs `theme_templates_all`. The console shows
  "Upgrade to Growth to switch". The published theme document is kept as it is; saving a
  draft, publishing and restoring need `theme_editor`, and a draft is re-checked on publish
  (a downgrade between the two refuses it). Discarding a draft is always allowed.
- Domains: a domain the brand already has keeps verifying and serving and can be removed;
  adding one needs `custom_domains`.
- Limits: existing products/staff/looks are never removed; only adding more is refused.


## Parked features (platform flags)

Shiprocket and the AI studio (FASHN try-on, AI image quotas and packs) are kept in the code
but parked behind platform flags that default to **off** (`app/core/flags.py`,
`FEATURE_SHIPROCKET`, `FEATURE_AI_STUDIO`). A flag is not a plan feature: while it is off
nobody has the feature, whatever their plan.

While a flag is off:
- its endpoints answer **403 `FEATURE_DISABLED`** (route dependency `flag_required`, and
  `require_feature` for the parked plan features); AI packs can't be bought;
- its scheduled jobs don't run (`shipment-sync` is left out of the scheduler;
  `has_feature` returns False for background jobs);
- plan tables (`features` in billing and `/platform/admin/features`), billing limits
  (`ai_images`), packs, the setup checklist (Shiprocket, pickup) and the integrations list
  leave it out;
- the console hides its menu items and panels (`GET /platform/flags`, public, read once by
  `FlagsProvider`; everything stays hidden until the answer arrives).

Merchants ship with their own courier: the order screen keeps manual status changes, courier
name, tracking number and URL (`PATCH /admin/orders/{id}/shipment`), packing slips and invoices.
The backend suite forces both flags on (`tests/conftest.py`) so the parked features' tests keep
running; `tests/brands/test_platform_flags.py` checks the off state. Console tests render with
`FlagsProvider fixed={ALL_ON}`; `src/flags/flags.test.tsx` checks the off state.


## Store themes (theme engine)

A store's look is **data**: `app/themes/schemas.py` (`ThemeDocument`) with design tokens
(colours, fonts, radius, spacing) and an ordered list of typed sections, each with closed
settings (unknown keys are refused; links must be a store path or `https://`). The storefront
mirrors it in `src/types/theme.ts`.

- **Templates** are presets of the one engine (`app/themes/presets.py`), listed in one place,
  the template registry (`app/themes/registry.py`: name, description, `in_gallery`,
  `every_plan`). Today: **Classic** (default for new stores, every plan, Basic's only template)
  and **Pulse** (Growth and above). Both are Ecomme's own designs (schema version 2). Migration
  `e2a4c6e8f0b1` retired modern, luxe, street and ethnic: street stores moved to Pulse, the rest
  to Classic. Their old versions stay in the history but can't be restored. `PUT /brand/store`
  still accepts the old names and maps them. Adding a template: `docs/adding-a-template.md`.
- **Who picks.** Merchants pick from `GET /brand/theme/templates` (gallery templates only, with
  `available` per plan). Operators can put any registered template live on any brand,
  including ones not in the gallery: `GET /platform/admin/templates` and
  `POST /platform/admin/brands/{id}/template` (in the brand's activity log; it publishes the
  preset as a version with source `operator`). In the console this is the Template picker on
  each row of Platform admin → Brands.
- **Customise store** (console `/customise`, every plan): logo, store name, brand colours
  (suggested from the logo's colours), homepage banners (the CMS hero banner section: upload,
  reorder, link to a category or product), announcement bar text and WhatsApp number. It saves
  through `PUT /brand/store`, the CMS sections API and `PUT /admin/cms/site`
  (`announcement_text`/`announcement_link` added to site settings). The brand colours win over
  the template's accent and surface colours.
- **Published, draft, history.** `store_themes` holds what shoppers see and an optional draft.
  Every publish appends a `store_theme_versions` row; restoring copies an old version into the
  draft. A store without a row (created before the engine, or a test store) gets its template's
  preset as version 1 on first read.
- **API** (`/brand/theme`, brand managers, every write in the activity log): `GET` (published,
  draft, `editable`), `PUT /draft`, `POST /draft/template`, `DELETE /draft`, `POST /publish`,
  `GET /versions`, `POST /versions/{n}/restore`. Choosing a template in store settings
  (`PUT /brand/store` with `theme`) publishes that template's preset as a new version.
- **Storefront.** `GET /storefront/resolve` returns the published document as `theme` (cache
  headers unchanged; the storefront fetches it `no-store`). The home page draws the enabled
  sections in order. If the API sends no document (an older API during a deploy, or
  `DEV_THEME_OVERRIDE`), `lib/storefront/themeFallback.ts` holds copies of the presets.
