# Store Onboarding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Clients sign up, give every required detail, pay, and wait for review on ecommee.online; the platform team reviews, sets up and makes stores live from a new Applications tab.

**Architecture:** One `store_applications` row per brand (answers as JSON) in a new backend module `app/onboarding`, with brand endpoints (save, submit) and platform-admin endpoints (list, detail, set up, make live, ask for changes). The console gets a `/start` wizard, a review gate, and an Applications tab in the Platform console.

**Tech Stack:** FastAPI + SQLAlchemy async + Alembic; React + react-router + Vitest.

**Spec:** `docs/superpowers/specs/2026-12-12-store-onboarding-design.md`

## Global Constraints
- Statuses: `DRAFT`, `SUBMITTED`, `CHANGES_REQUESTED`, `LIVE`.
- Products at sign-up: at least 3; at most 5 on BASIC, 15 on PRO. Each needs photo URL, name, price > 0.
- Required answers: name/phone (account), store name, logo URL, about, categories (≥1), ≥3 products, delivery charge, delivery time, COD yes/no, returns policy, shop address, plan code (BASIC or PRO), billing period.
- Only brands with an application that is not LIVE are held for review; brands without one are unaffected.
- Copy (success page): heading "Your brand is registered"; text "It's in review and we're making your store live. Please wait — we'll message you on WhatsApp. Come back later."
- Backend tests: `backend/scripts/test.sh <paths>` with `TEST_IMAGE=tws-ecommerce-zeen-api`. Console: `npx vitest run`, `npx tsc --noEmit -p .`, `npx eslint src`.
- Commits end with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus
1. A client who reloads mid-wizard or signs in later resumes at the first unfinished step, answers intact.
2. A brand in review never reaches the console pages by URL (gate holds on every route, not just `/`).
3. "Set up store" run twice creates no duplicate categories, products or pages.
4. A brand without an application (Alzam, demo, existing customers) is never gated or listed as waiting.
5. Pay-later path when online billing is off: submit still works and the application shows "not paid".

---

### Task 1: Application model, rules and brand endpoints

**Files:** Create `backend/app/onboarding/{__init__,models,rules,schemas,router}.py`, migration `backend/migrations/versions/<id>_store_applications.py` (down_revision `27c7450bd9cd`); modify `backend/app/models/registry.py`, `backend/app/api/v1.py`. Test `backend/tests/brands/test_onboarding.py`.

**Interfaces — Produces:**
- `StoreApplication(IdMixin, TenantMixin, TimestampMixin)`: `status: str`, `answers: dict (JSONB)`, `plan_code: str|None`, `billing_period: str`, `review_note: str|None`, `submitted_at`, `live_at`, `set_up_at` (nullable datetimes). Unique per tenant.
- `rules.missing(answers: dict, plan_code: str|None) -> list[str]` — human messages naming the step, e.g. "Look: add your logo".
- `rules.product_limit(plan_code) -> int` (BASIC 5, PRO 15).
- Brand endpoints (BrandManager): `GET /brand/application` → `ApplicationRead|None`; `PUT /brand/application` body `{answers: dict, plan_code?, billing_period?}` merges answers (creates DRAFT if none; 409 when SUBMITTED or LIVE); `POST /brand/application/submit` → 400 with `missing` list in details when incomplete, else SUBMITTED.
- `async def under_review(session, tenant_id) -> bool` (application exists and status != LIVE).

- [ ] Tests first: save merges answers; resubmitting while SUBMITTED is refused; submit with missing logo names "Look"; more than 5 products on BASIC refused; complete answers submit → SUBMITTED; CHANGES_REQUESTED can be edited and resubmitted. Run → fail.
- [ ] Implement; run → pass; commit.

### Task 2: Pay now at sign-up

**Files:** Modify `backend/app/subscriptions/billing.py`; test in `backend/tests/brands/test_onboarding.py`.
- [ ] Test: a brand with a non-LIVE application checking out BASIC gets no `start_at` (charged now) and its first charge includes the ₹500 setup. Run → fail.
- [ ] Implement: in `start_checkout`, `trial_end = None` when `under_review(...)`. Run → pass; commit.

### Task 3: Platform-admin review endpoints and store set-up

**Files:** Create `backend/app/onboarding/setup.py`, `backend/app/onboarding/admin_router.py`; emails in `backend/app/notifications/platform_emails.py`. Test `backend/tests/brands/test_onboarding_admin.py`.

**Interfaces — Produces:**
- `GET /platform/admin/applications/summary` → `{waiting, live_last_7_days, revenue_this_month}` (waiting = SUBMITTED; revenue = sum of plan payments `amount` paid this calendar month, paise).
- `GET /platform/admin/applications?status=` → rows `{brand_id, brand_name, subdomain, owner_name, owner_email, owner_phone, status, plan_code, billing_period, paid, submitted_at, live_at}` newest first; DRAFT included.
- `GET /platform/admin/applications/{brand_id}` → row + `answers` + `review_note` + `set_up_at`.
- `POST .../{brand_id}/setup` → applies answers via `setup.apply(session, tenant)`; idempotent.
- `POST .../{brand_id}/live` → store published, status LIVE, `live_at`, email owner (`application_live`).
- `POST .../{brand_id}/changes` `{note}` → CHANGES_REQUESTED, note saved, email owner (`application_changes`).
- All audited with `record_platform_event`.
- [ ] Tests first: non-admin refused; list/summary counts; set up twice → categories/products/pages not duplicated, colours/logo/shipping/COD set; live publishes and queues email; changes stores note. Run → fail.
- [ ] Implement; run → pass; commit.

### Task 4: Console — wizard, success page, review gate, sign-up links

**Files:** Create `admin-frontend/src/api/onboarding.ts`, `admin-frontend/src/features/onboarding/{StartWizard,steps,InReview,onboarding.css}.tsx`; modify `App.tsx` (route `/start`, `/register` → `/start`), `layouts/AdminLayout.tsx` (gate), `src/app/admin/serverRoutes.ts`, `backend/app/stores/storefront.py` (`signup_url` → `/start`). Tests `src/features/onboarding/*.test.tsx`.

**Interfaces — Consumes:** Task 1 endpoints; `/catalogue/images/upload` (returns `{url}`); `getBilling()` plans and `online_billing`; `usePlanCheckout`.
- Steps: You → Your shop → Look → Products → Delivery & payments → Plan & pay. Each Next saves (`PUT`). Step 1 calls `merchantRegister`; step 2 calls `registerBrand` then `openBrand`. Resume: signed-in brand with DRAFT/CHANGES_REQUESTED opens `/start` at the first step `missing` names.
- Plan & pay: shows first payment = price + setup; "Pay ₹X" when online billing is on (then submit), else "Submit — we'll send a payment link on WhatsApp".
- `InReview`: the success copy; shown at every console route while SUBMITTED; on CHANGES_REQUESTED shows the note and a "Fix my details" button to `/start`.
- [ ] Tests first: required-field errors block Next; product photos required, max per plan; resume at first unfinished step; submit shows the success page; gate shows InReview on `/orders` for a SUBMITTED brand and nothing for a brand without application. Run → fail.
- [ ] Implement; run → pass; commit.

### Task 5: Platform console — Applications tab

**Files:** Create `admin-frontend/src/features/platform/ApplicationsTab.tsx`; modify `PlatformConsole.tsx` (first tab), `api/platform.ts`. Test `ApplicationsTab.test.tsx`.
- Summary tiles (Waiting for review, Live in the last 7 days, Received this month), status filter, rows with Paid/Not paid, detail panel with answers, logo and product photos, buttons Set up store / Make live / Ask for changes (note).
- [ ] Tests first; implement; run → pass; commit.

### Task 6: Whole-branch checks and review
- [ ] Full console suite, tsc, eslint; full backend suite; browser check of `/start` → success page → Applications tab → Make live.
- [ ] Final review subagent; fix Critical/Important with tests.
