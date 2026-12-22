import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { P } from "../auth/permissions";
import { mockFetch, ok, profile, route } from "../test/fetchMock";
import { renderApp } from "../test/renderApp";
import { clearAllSessions, savePlatformTokens, setBrandId } from "../utils/storage";

const ALL = Object.values(P);
const BASIC_FEATURES = { team_roles: false, audit_log: false };
const PRO_FEATURES = { team_roles: true, audit_log: true };
const ACCOUNT = { id: "acc-1", email: "o@x.example", name: "Owner", phone: null, status: "ACTIVE", is_platform_admin: false, created_at: "2026-12-01T00:00:00Z" };

function billing(features: Record<string, boolean>) {
  return {
    plan: { code: "BASIC", name: "Basic", features }, effective_plan: { code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, currency: "INR", features },
    subscription: { status: "ACTIVE", billing_provider: "manual", current_period_start: "2026-12-01T00:00:00Z", current_period_end: "2027-01-01T00:00:00Z", cancel_at_period_end: false, trial_used: true, lapsed: false, billing_period: "monthly", setup_fee_paid: true },
    usage: {}, limits: [], features: [], plans: [], online_billing: false, paused: false, trial_ends_at: null, trial_days_left: null, tax_percent: "0.00", packs: [],
  };
}

/** Merchant mode with a brand open; `billingResponse` undefined = billing never answers. */
async function setup(path: string, opts: { features?: Record<string, boolean> | null; role?: string; permissions?: string[]; pending?: boolean; brands?: number; billingExtra?: Record<string, unknown> } = {}) {
  savePlatformTokens("platform-access", "platform-refresh");
  setBrandId("brand-1");
  const features = opts.features === undefined ? BASIC_FEATURES : opts.features;
  mockFetch(
    route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
    route("GET", "/auth/me", () => ok(profile({ role: opts.role ?? "ADMIN", permissions: opts.permissions ?? ALL }))),
    route("GET", "/admin/dashboard", () => ok(OVERVIEW)),
    route("GET", "/admin/reports/sales", () => ok({ rows: [], summary: { orders: 0, revenue: "0", average_order_value: "0" }, currency: "INR" })),
    route("GET", "/brand/setup", () => ok({ required_done: 1, required_total: 1, items: [] })),
    route("GET", "/brands/me", () => ok(Array.from({ length: opts.brands ?? 1 }, (_, i) => ({ membership_id: `m${i}`, role: "OWNER", basic: i === 0, brand: { id: `brand-${i + 1}`, name: `B${i}` }, store: null })))),
    route("GET", "/brand/billing", () => (features === null ? { status: 403, body: { success: false, error: { code: "X", message: "no" } } } : ok({ ...billing(features), ...opts.billingExtra }))),
    route("GET", "/brand/store", () => ok({ id: "s", name: "Shop", subdomain: "shop", url: "http://shop", theme: "classic", logo_url: null, favicon_url: null, primary_color: null, secondary_color: null, published: true, published_at: null })),
    (_url, init) => ((init.method ?? "GET") === "GET" ? ok([]) : undefined),
  );
  if (opts.pending) {
    // Billing never answers: the plan stays unknown-and-loading.
    const answered = globalThis.fetch;
    vi.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) =>
      new URL(String(input)).pathname === "/api/v1/brand/billing" ? new Promise(() => undefined) : answered(input, init));
  }
  renderApp(path);
  return screen.findByRole("navigation", { name: "Admin sections" });
}

const METRIC = { order_count: 0, revenue: "0", previous_order_count: 0, previous_revenue: "0", order_count_change_pct: null, revenue_change_pct: null };
const OVERVIEW = {
  sales: { today: METRIC, week: METRIC, month: METRIC, total_order_count: 0, total_revenue: "0" },
  orders: { today: 0, pending: 0, processing: 0, shipped: 0, delivered: 0, cancelled: 0 }, products: { total: 0 },
  inventory: { low_stock_count: 0, out_of_stock_count: 0, low_stock_variants: [], out_of_stock_variants: [] },
  customers: { total: 0, new_today: 0, new_this_month: 0 },
  payments: { paid_count: 0, pending_count: 0, failed_count: 0, refunded_count: 0, today_paid_amount: "0" }, recent_orders: [],
  insights: {
    attention: { new_orders: 0, awaiting_packing: 0, awaiting_shipment: 0, in_transit: 0, advance_pending: 0 },
    comparison: { today_orders: 0, today_revenue: "0", yesterday_orders: 0, yesterday_revenue: "0", last_week_orders: 0, last_week_revenue: "0", orders_vs_yesterday_pct: null, revenue_vs_yesterday_pct: null, orders_vs_last_week_pct: null, revenue_vs_last_week_pct: null },
    last_30_days: { revenue: "0", orders: 0, average_order_value: "0", return_rate: null, cancellation_rate: null, cod_orders: 0, prepaid_orders: 0, cod_share_pct: null, new_customers: 0, returning_customers: 0 },
    visitors_today: null, visitors_note: "",
  },
};

// Settings and Profile in plain sight; the setup checklist is a tab under Settings (2026-12-20).
const BASIC_MENU = ["Home", "Orders", "Products", "Reviews", "My store", "Payments", "Delivery", "Plan & billing", "Settings", "Profile"];
// Pro's screens are one locked entry, so the menu fits the screen.
const MORE_ON_PRO = "More on Pro";

afterEach(() => clearAllSessions());

describe("Basic console menu", () => {
  it("shows the Basic entries, flat, then one locked More on Pro entry", async () => {
    const nav = await setup("/orders");
    await waitFor(() => expect(within(nav).getByRole("link", { name: "My store" })).toBeInTheDocument());
    const labels = within(nav).getAllByRole("link").map((a) => a.textContent?.trim());
    expect(labels).toEqual([...BASIC_MENU, MORE_ON_PRO]);
    expect(within(nav).getByRole("link", { name: /^More on Pro/ })).toHaveClass("nav-locked");
    expect(within(nav).getByRole("link", { name: /^More on Pro/ })).toHaveAttribute("href", "/billing");
    expect(within(nav).queryByRole("link", { name: "Setup checklist" })).not.toBeInTheDocument();
    expect(within(nav).queryByText("Sales")).not.toBeInTheDocument();
    expect(within(nav).queryByRole("button", { name: "Switch brand" })).not.toBeInTheDocument();
  });

  it("puts the setup checklist on a tab strip with Settings", async () => {
    const nav = await setup("/settings");
    await waitFor(() => expect(within(nav).getByRole("link", { name: "Settings" })).toHaveClass("active"));
    const tabs = await screen.findByRole("navigation", { name: "Settings pages" });
    expect(within(tabs).getAllByRole("link").map((a) => a.textContent)).toEqual(["Settings", "Setup checklist"]);
  });

  it("lists Coupons with Basic's own screens", async () => {
    const nav = await setup("/orders", { billingExtra: { is_basic: true, enabled_features: ["coupons", "priority_support", "audit_log"] } });
    await waitFor(() => expect(within(nav).getByRole("link", { name: "My store" })).toBeInTheDocument());
    const labels = within(nav).getAllByRole("link").map((a) => a.textContent?.trim());
    expect(labels).toEqual(["Home", "Orders", "Products", "Coupons", ...BASIC_MENU.slice(3), MORE_ON_PRO]);
    expect(within(nav).getByRole("link", { name: /^Coupons/ })).not.toHaveClass("nav-locked");
    expect(within(nav).queryByText("Sales")).not.toBeInTheDocument();
  });

  it("lists a Pro screen the team switched on for the store as a normal entry, the rest under More on Pro", async () => {
    const nav = await setup("/orders", { billingExtra: { is_basic: true, enabled_features: ["coupons", "abandoned_cart_list"] } });
    const carts = await within(nav).findByRole("link", { name: "Abandoned carts" });
    expect(carts).not.toHaveClass("nav-locked");
    expect(within(nav).getByRole("link", { name: /^More on Pro/ })).toBeInTheDocument();
  });

  it("has no Ads tracking or Lookbooks, and hides the extras that can't be billed yet, on Pro and for staff", async () => {
    // Staff without billing access: the plan is unknown, so only the platform switch can hide these.
    const nav = await setup("/orders", { features: null });
    expect(await within(nav).findByRole("link", { name: "Coupons" })).toBeInTheDocument();
    for (const name of [/ads tracking/i, /lookbooks/i, /instagram & google/i, /email campaigns/i]) {
      expect(within(nav).queryByRole("link", { name })).not.toBeInTheDocument();
    }
  });

  it("puts Products, Categories and Stock on one tab strip", async () => {
    const nav = await setup("/categories");
    await waitFor(() => expect(within(nav).getByRole("link", { name: "Products" })).toHaveClass("active"));
    const tabs = await screen.findByRole("navigation", { name: "Products pages" });
    expect(within(tabs).getAllByRole("link").map((a) => a.textContent)).toEqual(["Products", "Categories", "Stock"]);
    expect(within(tabs).getByRole("link", { name: "Categories" })).toHaveAttribute("aria-current", "page");
  });

  it("keeps the full menu for a plan with features", async () => {
    const nav = await setup("/orders", { features: PRO_FEATURES });
    expect(await within(nav).findByRole("link", { name: "Reports & analytics" })).toBeInTheDocument();
    expect(within(nav).getByText("Sales")).toBeInTheDocument();
    expect(within(nav).getByRole("button", { name: "Switch brand" })).toBeInTheDocument();
  });

  it("shows the full menu while the plan is unknown", async () => {
    const nav = await setup("/orders", { features: null });
    expect(await within(nav).findByRole("link", { name: "Reports & analytics" })).toBeInTheDocument();
  });

  it("keeps each entry's permission rules for staff", async () => {
    const nav = await setup("/orders", { role: "STAFF", permissions: [P.ordersView, P.catalogueView] });
    await waitFor(() => expect(within(nav).getByRole("link", { name: "Products" })).toBeInTheDocument());
    expect(within(nav).getByRole("link", { name: "Orders" })).toBeInTheDocument();
    expect(within(nav).queryByRole("link", { name: "Delivery" })).not.toBeInTheDocument();
    expect(within(nav).queryByRole("link", { name: "Plan & billing" })).not.toBeInTheDocument();
  });

  it("shows no menu entries or Switch brand while the plan is still loading", async () => {
    const nav = await setup("/orders", { pending: true });
    await screen.findByRole("heading", { name: "Orders", level: 2 });
    expect(within(nav).queryByRole("link", { name: "Reports & analytics" })).not.toBeInTheDocument();
    expect(within(nav).queryByRole("button", { name: "Switch brand" })).not.toBeInTheDocument();
  });

  it("keeps Switch brand for an account that already runs several brands", async () => {
    const nav = await setup("/orders", { brands: 2 });
    expect(await within(nav).findByRole("button", { name: "Switch brand" })).toBeInTheDocument();
  });

  it("shows My store to staff who can only edit website pages, opening Website pages", async () => {
    const nav = await setup("/orders", { role: "STAFF", permissions: [P.ordersView, P.cmsView] });
    expect(await within(nav).findByRole("link", { name: "My store" })).toHaveAttribute("href", "/cms");
  });

  it("opens the simple Basic dashboard at Home", async () => {
    await setup("/");
    expect(await screen.findByRole("heading", { name: "Hello, Owner" })).toBeInTheDocument();
    expect(screen.queryByText("Welcome back, Admin")).not.toBeInTheDocument();
  });

  it("keeps the full dashboard for other plans", async () => {
    await setup("/", { features: PRO_FEATURES });
    expect(await screen.findByText("Welcome back, Admin")).toBeInTheDocument();
  });
});
