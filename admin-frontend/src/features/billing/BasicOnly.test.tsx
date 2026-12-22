import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { P } from "../../auth/permissions";
import { mockFetch, ok, profile, route } from "../../test/fetchMock";
import { renderApp } from "../../test/renderApp";
import { clearAllSessions, savePlatformTokens, setBrandId } from "../../utils/storage";

const ACCOUNT = { id: "acc-1", email: "o@x.example", name: "Owner", phone: null, status: "ACTIVE", is_platform_admin: false, created_at: "2026-12-01T00:00:00Z" };
const billing = (on: boolean) => {
  const features = { customer_tags: on, email_campaigns: on };
  return {
    plan: { code: "BASIC", name: "Basic", features }, effective_plan: { code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, currency: "INR", features },
    subscription: null, usage: {}, limits: [], features: [], plans: [], online_billing: false, paused: false, trial_ends_at: null, trial_days_left: null, tax_percent: "0.00", packs: [],
  };
};

async function open(path: string, featuresOn: boolean) {
  savePlatformTokens("platform-access", "platform-refresh");
  setBrandId("brand-1");
  mockFetch(
    route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
    route("GET", "/auth/me", () => ok(profile({ role: "ADMIN", permissions: Object.values(P) }))),
    route("GET", "/brand/billing", () => ok(billing(featuresOn))),
    route("GET", "/brand/store", () => ok({ id: "s", name: "Shop", subdomain: "shop", url: "http://shop", theme: "classic", logo_url: null, favicon_url: null, primary_color: null, secondary_color: null, published: true, published_at: null })),
    (_url, init) => ((init.method ?? "GET") === "GET" ? ok([]) : undefined),
  );
  renderApp(path);
  return screen.findByRole("main");
}

afterEach(() => clearAllSessions());

describe("pages Basic doesn't include", () => {
  it("shows a not-in-your-plan notice instead of an extra on Basic, with nothing to buy", async () => {
    const main = await open("/campaigns", false);
    expect(await within(main).findByText("This isn't part of your plan.")).toBeInTheDocument();
    expect(within(main).queryByRole("link", { name: "See plans" })).not.toBeInTheDocument();
    expect(within(main).queryByRole("heading", { name: "Email campaigns" })).not.toBeInTheDocument();
  });

  it("shows the page when the plan includes more than Basic", async () => {
    const main = await open("/campaigns", true);
    expect(await within(main).findByRole("heading", { name: "Email campaigns", level: 2 })).toBeInTheDocument();
    expect(within(main).queryByText("Not included in Basic")).not.toBeInTheDocument();
  });

  it("shows a notice instead of the GST page on Basic (no GST on Basic)", async () => {
    const main = await open("/gst", false);
    expect(await within(main).findByText("Not included in Basic")).toBeInTheDocument();
    expect(within(main).queryByRole("heading", { name: "Tax & GST settings" })).not.toBeInTheDocument();
  });

  it("opens Online payments with only the Razorpay settings", async () => {
    const main = await open("/online-payments", false);
    expect(await within(main).findByRole("heading", { name: "Online payments — Razorpay" })).toBeInTheDocument();
    expect(within(main).queryByText(/Google Sheet/i)).not.toBeInTheDocument();
  });
});
