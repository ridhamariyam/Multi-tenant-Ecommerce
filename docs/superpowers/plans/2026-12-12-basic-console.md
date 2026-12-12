# Basic Console Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Basic brands get a flat 11-entry console menu with tab strips over existing pages, hidden pages show an upgrade notice, and Basic owners cannot run more than one brand.

**Architecture:** "Basic" = the brand's effective plan has no features on. Backend exposes it (`basic` on `/brands/me` entries) and refuses a second self-serve brand. In the console, the billing fetch moves from `PlanGate` into a `PlanProvider` wrapping the whole layout so the sidebar can read it; a `BASIC_NAV` config drives the sidebar, a `BasicTabs` strip and a `BasicOnly` route guard.

**Tech Stack:** FastAPI + SQLAlchemy (pytest via `backend/scripts/test.sh`), React + react-router + Vitest (admin-frontend).

**Spec:** `docs/superpowers/specs/2026-12-12-basic-console-design.md`

## Global Constraints

- Basic test: `plan known AND no feature true`. Unknown plan (billing null) = full menu.
- Pro/Growth/Platform menus unchanged (`NAV_GROUPS` untouched).
- Plan & billing on Basic: only the plan and what is due (Task 4b).
- Menu labels exactly: Home, Orders, Products, Customers, Coupons, Reviews, My store, Payments, Delivery, GST & invoices, Plan & billing.
- Tab labels exactly: Dashboard · Setup checklist; Products · Categories · Stock; Look & banners · Store details · Website pages; Payments received · Cash on delivery · Online payments.
- Operator "Set up a client store" (`POST /platform/admin/clients`) must still work for an account owning a Basic brand.
- Admin Vitest needs the existing 20s timeouts; run tests per file.

## Review Focus

1. Staff (non-admin) on a Basic brand: entries keep today's permission/adminOnly rules (a staff without settings.view sees no Delivery). Test in Task 3.
2. Billing still loading on first paint: full menu must not flash Basic-hidden pages as broken; sidebar shows full menu until billing arrives (unknown = full). Test in Task 3.
3. Paused Basic brand: paywall still shows for non-open pages; PlanGate behaviour unchanged after the provider split. Existing PlanGate tests must pass (Task 2).
4. Account owning a Pro brand and a Basic brand: registering another brand is refused (owns a Basic brand). Test in Task 1.
5. Direct URL to a hidden page on Basic (`/campaigns`, `/integrations`): upgrade notice, not the page; `/integrations?only=payments` style not needed — Payments → Online payments goes to `/online-payments`. Test in Task 4.

---

### Task 1: Backend — `basic` flag and one brand per Basic owner

**Files:**
- Modify: `backend/app/subscriptions/entitlements.py` (add `async def is_basic(session, tenant_id) -> bool`)
- Modify: `backend/app/brands/schemas.py` (`BrandMembershipRead.basic: bool = False`)
- Modify: `backend/app/brands/service.py` (`memberships()` fills `basic`)
- Modify: `backend/app/brands/router.py` (`register_brand` guard)
- Modify: `backend/app/core/error_codes.py` (`BrandErrorCode.ONE_BRAND_ON_BASIC = "BRAND_ONE_ON_BASIC"`)
- Test: `backend/tests/brands/test_basic_one_brand.py`

**Interfaces:**
- Produces: `is_basic(session, tenant_id) -> bool` = entitlements not unrestricted, plan_code not None, `features` empty. `GET /brands/me` items gain `"basic": bool`. `POST /brands/register` → 409 `BRAND_ONE_ON_BASIC` when the account is ACTIVE OWNER of any brand with `is_basic` true.

- [ ] Step 1: tests: `test_a_basic_owner_cannot_register_a_second_brand` (make_brand(owner, "A", plan="TRIAL") then POST register → 409, code BRAND_ONE_ON_BASIC); `test_a_pro_owner_can` (plan="PRO" → second register 201); `test_owner_with_pro_and_basic_is_refused`; `test_brands_me_reports_basic` (TRIAL → basic true, PRO → false); `test_operator_client_store_ignores_the_rule` (existing account owning TRIAL brand gets a client store via operator endpoint, 201).
- [ ] Step 2: run `./scripts/test.sh tests/brands/test_basic_one_brand.py` → FAIL.
- [ ] Step 3: implement; guard lives in the router (not `BrandService.register`, which the operator path shares).
- [ ] Step 4: run the new file + `tests/brands` folder → PASS (fix any existing test that registers two TRIAL brands for one owner by giving the first `plan="PRO"`).

### Task 2: Console — PlanProvider around the whole layout

**Files:**
- Modify: `admin-frontend/src/features/billing/PlanGate.tsx` (export `PlanProvider` owning fetch + context; `PlanGate` consumes `usePlanState()` for banners/paywall)
- Modify: `admin-frontend/src/layouts/AdminLayout.tsx` (wrap sidebar + content in `PlanProvider`)
- Create: `admin-frontend/src/features/billing/basic.ts` — `export function isBasic(billing: Billing | null): boolean`
- Test: `admin-frontend/src/features/billing/basic.test.ts`

**Interfaces:**
- Produces: `PlanProvider({children})`, `usePlanState(): { billing, refresh }` (unchanged shape), `isBasic(billing)`: `!!billing?.effective_plan && !Object.values(billing.effective_plan.features).some(Boolean)`.

- [ ] Step 1: tests for `isBasic`: null → false; all-false features → true; one true → false.
- [ ] Step 2: implement; move fetch effect into `PlanProvider` (it needs `pathname` for the `/billing` refetch — keep that).
- [ ] Step 3: run `npx vitest run src/features/billing` and `src/layouts` → PASS; `npx tsc --noEmit -p .` clean.

### Task 3: Console — Basic sidebar and tab strip

**Files:**
- Modify: `admin-frontend/src/routes.ts` — add `BASIC_NAV: BasicEntry[]` where `interface BasicEntry extends NavItem { tabs?: { path: string; label: string; permission?: string; adminOnly?: boolean; brandOnly?: boolean }[] }`, and `BASIC_HIDDEN: string[]` = `["/reports","/analytics","/campaigns","/lookbooks","/ai-studio","/team","/staff","/users","/roles","/activity","/audit-logs","/return-reasons","/integrations"]`.
- Modify: `admin-frontend/src/layouts/Sidebar.tsx` — Basic: flat list from `BASIC_NAV`, no group headings; entry active when current path matches the entry or any of its tabs.
- Create: `admin-frontend/src/layouts/BasicTabs.tsx` — rendered in AdminLayout above the outlet on Basic when the path matches a tab of an entry with ≥2 visible tabs; `NavLink`s with class `basic-tabs`.
- Modify: `admin-frontend/src/layouts/BrandSwitcher.tsx` — no "Switch brand" button on Basic.
- Modify: `admin-frontend/src/layouts/Header.tsx` — section title lookup also searches `BASIC_NAV` tabs.
- CSS: `admin-frontend/src/screens/admin.css` (`.basic-tabs` horizontal scroll strip, 44px tap targets).
- Test: `admin-frontend/src/layouts/BasicNav.test.tsx`

BASIC_NAV (path → tabs):
`/` Home [`/` Dashboard, `/setup` Setup checklist (adminOnly, brandOnly)]; `/orders` Orders; `/products` Products [`/products` Products, `/categories` Categories, `/inventory` Stock]; `/customers`; `/coupons`; `/reviews`; `/customise` My store (adminOnly, brandOnly) [`/customise` Look & banners, `/store` Store details, `/cms` Website pages (P.cmsView)]; `/payments` Payments [`/payments` Payments received, `/cod` Cash on delivery, `/online-payments` Online payments (P.settingsView)]; `/delivery` Delivery; `/gst` GST & invoices; `/billing` Plan & billing (adminOnly, brandOnly). Entry/tab permissions copy the matching `NAV_GROUPS` item.

- [ ] Step 1: tests (render AdminLayout via AppRoutes with mocked `/brand/billing` all-false features): sidebar shows exactly the 11 labels in order and no "Reports & analytics"/"Integrations"/"Team"; no group heading "Sales"; on `/categories` the tab strip shows Products · Categories · Stock with Categories current; no "Switch brand"; with a feature on (Pro) the old menu incl. "Reports & analytics" shows; staff without `settings.view` sees no Delivery; billing pending → full menu.
- [ ] Step 2: run → FAIL. Step 3: implement. Step 4: run file + `src/layouts` → PASS.

### Task 4: Console — hidden-page guard, Online payments page, Brands page

**Files:**
- Create: `admin-frontend/src/features/billing/BasicOnly.tsx` — `BasicUpgradeGuard({children})`: on Basic and path in `BASIC_HIDDEN` renders panel "This is part of Pro" + one line + `Link` "See plans" to `/billing`; else children.
- Modify: `admin-frontend/src/App.tsx` — wrap the outlet routes with the guard (once, in AdminLayout content, not per route); add route `online-payments` → `guard(P.settingsView, <OnlinePayments />)`.
- Create: `admin-frontend/src/features/settings/OnlinePayments.tsx` — PageHeader "Online payments" + `<PaymentGatewayPanel canEdit={can(P.settingsManage)} />` only.
- Modify: `admin-frontend/src/layouts/AdminLayout.tsx` (guard placement), `admin-frontend/src/app/admin/serverRoutes.ts` (add `online-payments` to the direct-load allow-list; its sync test must pass).
- Modify: `admin-frontend/src/screens/Brands.tsx` + `admin-frontend/src/types/platform.ts` (`BrandMembership.basic?: boolean`): hide `CreateBrand` when any brand is `basic`; show one muted line "Basic includes one store. Upgrade to Pro to run more." instead.
- Test: `admin-frontend/src/features/billing/BasicOnly.test.tsx`, extend `src/screens/merchant.test.tsx`.

- [ ] Step 1: tests: Basic at `/campaigns` → "This is part of Pro" + "See plans" link, page content absent; Pro at `/campaigns` → page renders; Basic at `/online-payments` → Razorpay panel heading present, no Google Sheets panel; Brands list with `basic: true` → no "+ Create another brand", upgrade line shown.
- [ ] Step 2: FAIL. Step 3: implement. Step 4: run files, `src/app`, full `tsc` + `eslint` on changed files → PASS.

### Task 4b: Console — minimal Plan & billing on Basic (user request 2026-12-12: "just his plan and his due")

**Files:**
- Create: `admin-frontend/src/features/billing/BasicBilling.tsx` — `BasicBilling({ data }: { data: Billing })`
- Modify: `admin-frontend/src/features/billing/BillingSection.tsx` — `isBasic(data)` → render `BasicBilling` instead of `BillingView`
- Test: `admin-frontend/src/features/billing/BasicBilling.test.tsx`

One panel, nothing else (no limits table, plan grid, packs, referral card, footnote):
- Heading: plan name (`effective_plan.name`, Custom shows its own name e.g. "Custom").
- Price line: `₹699/month` (yearly: `₹6,990/year`) from `effective_plan` for `subscription.billing_period`.
- Status line: TRIALING → "Free trial until 19 Dec 2026"; ACTIVE → "Paid until <period end>"; paused → "Your store is paused until you pay".
- Due block: "Due on <current_period_end>: <amount>" where amount = period price + (`subscription.setup_fee_paid` ? 0 : `effective_plan.setup_fee`), with "(includes ₹X one-time setup)" when the setup part > 0.
- Action: public plan with `online_billing` → button "Pay <amount>" using the existing `startCheckout` + `authorizeSubscription` + `confirmCheckout` flow (extract the existing `upgrade` handler into `usePlanCheckout()` in `razorpayCheckout.ts` or a sibling hook, reused by both views). Otherwise (Custom quote / online billing off) → text "We'll send you a payment link on WhatsApp. Questions? Call 9037206737."

- [ ] Step 1: tests: Basic trial (BASIC 79900, setup_fee 0, period end 2026-12-19) → shows "Basic", "₹799/month", "Free trial until", "Due on 19 Dec 2026", "₹799", a "Pay ₹799" button, and no "Pro" plan card / "Refer" text; Custom 69900 with setup paid → "₹699", no setup line, payment-link text, no Pay button; setup unpaid 50000 → "includes ₹500 one-time setup" and due ₹1,199.
- [ ] Step 2: FAIL. Step 3: implement. Step 4: run `src/features/billing` → PASS.

### Task 5: Verify in the browser and wrap up

- [ ] Rebuild local api (`docker compose -p tws-ecommerce-zeen up -d --no-deps --build --wait api`, check `df -h /` first), run console dev, sign in as a Basic test brand, check sidebar on 390px and 1280px widths, tabs, hidden-page notice, no Switch brand.
- [ ] Update memory; report. Commit only with the user's OK.
