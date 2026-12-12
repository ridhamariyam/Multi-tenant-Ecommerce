import { screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { P } from "../auth/permissions";
import { mockFetch, ok, profile, route } from "../test/fetchMock";
import { renderApp } from "../test/renderApp";
import { clearAllSessions, savePlatformTokens, setBrandId } from "../utils/storage";

const ALL = Object.values(P);
const BASIC_FEATURES = { lookbooks: false, team_roles: false, audit_log: false };
const PRO_FEATURES = { lookbooks: true, team_roles: true, audit_log: true };
const ACCOUNT = { id: "acc-1", email: "o@x.example", name: "Owner", phone: null, status: "ACTIVE", is_platform_admin: false, created_at: "2026-12-01T00:00:00Z" };

function billing(features: Record<string, boolean>) {
  return {
    plan: { code: "BASIC", name: "Basic", features }, effective_plan: { code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, currency: "INR", features },
    subscription: { status: "ACTIVE", billing_provider: "manual", current_period_start: "2026-12-01T00:00:00Z", current_period_end: "2027-01-01T00:00:00Z", cancel_at_period_end: false, trial_used: true, lapsed: false, billing_period: "monthly", setup_fee_paid: true },
    usage: {}, limits: [], features: [], plans: [], online_billing: false, paused: false, trial_ends_at: null, trial_days_left: null, tax_percent: "0.00", packs: [],
  };
}

/** Merchant mode with a brand open; `billingResponse` undefined = billing never answers. */
async function setup(path: string, opts: { features?: Record<string, boolean> | null; role?: string; permissions?: string[]; pending?: boolean; brands?: number } = {}) {
  savePlatformTokens("platform-access", "platform-refresh");
  setBrandId("brand-1");
  const features = opts.features === undefined ? BASIC_FEATURES : opts.features;
  mockFetch(
    route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
    route("GET", "/auth/me", () => ok(profile({ role: opts.role ?? "ADMIN", permissions: opts.permissions ?? ALL }))),
    route("GET", "/brands/me", () => ok(Array.from({ length: opts.brands ?? 1 }, (_, i) => ({ membership_id: `m${i}`, role: "OWNER", basic: i === 0, brand: { id: `brand-${i + 1}`, name: `B${i}` }, store: null })))),
    route("GET", "/brand/billing", () => (features === null ? { status: 403, body: { success: false, error: { code: "X", message: "no" } } } : ok(billing(features)))),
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

const BASIC_MENU = ["Home", "Orders", "Products", "Customers", "Coupons", "Reviews", "My store", "Payments", "Delivery", "GST & invoices", "Plan & billing"];

afterEach(() => clearAllSessions());

describe("Basic console menu", () => {
  it("shows exactly the eleven Basic entries, flat, and nothing Basic doesn't include", async () => {
    const nav = await setup("/orders");
    await waitFor(() => expect(within(nav).getByRole("link", { name: "My store" })).toBeInTheDocument());
    const labels = within(nav).getAllByRole("link").map((a) => a.textContent?.trim());
    expect(labels).toEqual(BASIC_MENU);
    expect(within(nav).queryByText("Sales")).not.toBeInTheDocument();
    expect(within(nav).queryByRole("button", { name: "Switch brand" })).not.toBeInTheDocument();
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
});
