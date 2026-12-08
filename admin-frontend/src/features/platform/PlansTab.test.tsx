import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../../App";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { AuthProvider } from "../../auth/AuthContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { savePlatformTokens } from "../../utils/storage";

const FEATURES = [
  { key: "custom_domains", label: "Your own domain", description: "" },
  { key: "lookbooks", label: "Lookbooks", description: "" },
  { key: "shiprocket", label: "Shiprocket shipping", description: "" },
  { key: "ai_studio", label: "AI studio", description: "" },
];
const plan = (code: string, name: string, monthly: number, extra: Record<string, unknown> = {}) => ({
  code, name, monthly_price: monthly, yearly_price: monthly * 10, setup_fee: 50000, currency: "INR",
  product_limit: 50, staff_limit: 1, published_look_limit: 2, monthly_message_quota: 0, monthly_ai_images: 0, monthly_order_limit: 100,
  features: { custom_domains: true, lookbooks: true, shiprocket: false, ai_studio: false },
  is_active: true, is_public: true, ...extra,
});
const PLANS = [
  plan("BASIC", "Basic", 69900),
  plan("CUSTOM", "Custom", 0, { is_public: false, product_limit: null, staff_limit: null, published_look_limit: null }),
];
const BRAND = {
  brand: { id: "b-9", name: "Big Chain", slug: "big-chain", description: null, logo_url: null, contact_email: null, phone: null, currency: "INR", status: "ACTIVE", owner_account_id: "a", created_at: "", updated_at: "" },
  store: null, member_count: 1, suspended_at: null, suspension_reason: null,
};
const OPERATOR = { id: "acc-ops", email: "ops@platform.example", name: "Ops", phone: null, status: "ACTIVE", is_platform_admin: true, created_at: "2026-11-01T00:00:00Z" };
const OVERVIEW = { brands_total: 1, brands_active: 1, brands_suspended: 0, stores_published: 1, domains_pending: 0, merchant_accounts: 1 };
const body = (init: RequestInit) => JSON.parse(String(init.body));

function renderPlans() {
  savePlatformTokens("platform-access", "platform-refresh");
  render(
    <AuthProvider>
      <MemoryRouter initialEntries={["/platform"]}>
        <FlagsProvider fixed={ALL_ON}><AppRoutes /></FlagsProvider>
      </MemoryRouter>
    </AuthProvider>,
  );
}

function routes() {
  return mockFetch(
    route("GET", "/platform/auth/me", () => ok(OPERATOR)),
    route("GET", "/platform/admin/overview", () => ok(OVERVIEW)),
    route("GET", "/platform/admin/brands", () => ok([BRAND])),
    route("GET", "/platform/admin/plans", () => ok(PLANS)),
    route("GET", "/platform/admin/features", () => ok(FEATURES)),
    route("GET", "/platform/admin/settings", () => ok({ trial_days: 7, plan_tax_percent: "0.00" })),
    route("PUT", "/platform/admin/plans/BASIC", (_u, init) => ok({ ...PLANS[0], ...body(init) })),
    route("PUT", "/platform/admin/settings", (_u, init) => ok(body(init))),
    route("GET", "/platform/admin/brands/b-9/custom-terms", () => ok(null)),
    route("PUT", "/platform/admin/brands/b-9/custom-terms", (_u, init) => ok({ ...PLANS[1], ...body(init) })),
    route("GET", "/platform/admin/usage", () => ok([{
      brand_id: "b-9", brand_name: "Big Chain", plan: "GROWTH", status: "ACTIVE", period: "2026-11",
      messages_used: 812, messages_allowance: 1000, ai_images_used: 3, ai_images_allowance: 10,
      message_pack_credits: 1000, ai_image_pack_credits: 0,
    }])),
  );
}

describe("operator Plans tab", () => {
  it("edits every price, limit and feature of a plan, in paise", async () => {
    const { calls } = routes();
    renderPlans();
    await userEvent.click(await screen.findByRole("tab", { name: "Plans" }));
    const basic = await screen.findByRole("form", { name: "Plan BASIC" });

    expect(within(basic).getByLabelText("Monthly price ₹ (BASIC)")).toHaveValue("699");
    expect(within(basic).getByLabelText("Yearly price ₹ (BASIC)")).toHaveValue("6990");
    expect(within(basic).getByLabelText("Setup fee ₹ (once) (BASIC)")).toHaveValue("500");
    const monthly = within(basic).getByLabelText("Monthly price ₹ (BASIC)");
    await userEvent.clear(monthly);
    await userEvent.type(monthly, "749.50");
    const messages = within(basic).getByLabelText("WhatsApp/SMS messages a month (BASIC)");
    await userEvent.clear(messages);
    await userEvent.type(messages, "50");
    await userEvent.click(within(basic).getByLabelText("Shiprocket shipping"));
    await userEvent.click(within(basic).getByRole("button", { name: "Save BASIC" }));

    expect(await within(basic).findByText("Basic saved.")).toBeInTheDocument();
    const saved = body(calls.find((c) => c.url.pathname.endsWith("/platform/admin/plans/BASIC"))!.init);
    expect(saved).toMatchObject({
      name: "Basic", monthly_price: 74950, yearly_price: 699000, setup_fee: 50000, product_limit: 50, staff_limit: 1,
      published_look_limit: 2, monthly_message_quota: 50, monthly_ai_images: 0, monthly_order_limit: 100, is_active: true, is_public: true,
    });
    expect(saved.features).toEqual({ custom_domains: true, lookbooks: true, shiprocket: true, ai_studio: false });
  });

  it("never lets Custom onto the public price list", async () => {
    routes();
    renderPlans();
    await userEvent.click(await screen.findByRole("tab", { name: "Plans" }));
    const custom = await screen.findByRole("form", { name: "Plan CUSTOM" });

    expect(within(custom).getByLabelText("On the public price list")).toBeDisabled();
  });

  it("saves the trial length and plan tax", async () => {
    const { calls } = routes();
    renderPlans();
    await userEvent.click(await screen.findByRole("tab", { name: "Plans" }));
    const settings = await screen.findByRole("form", { name: "Platform settings" });
    const trial = within(settings).getByLabelText("Free trial (days)");
    await userEvent.clear(trial);
    await userEvent.type(trial, "10");
    await userEvent.click(within(settings).getByRole("button", { name: "Save settings" }));

    expect(await within(settings).findByText("Settings saved.")).toBeInTheDocument();
    expect(body(calls.find((c) => c.url.pathname.endsWith("/platform/admin/settings") && c.init.method === "PUT")!.init))
      .toEqual({ trial_days: 10, plan_tax_percent: "0" });
  });

  it("sets a Custom brand's own quote", async () => {
    const { calls } = routes();
    renderPlans();
    await userEvent.click(await screen.findByRole("tab", { name: "Plans" }));
    const quotes = await screen.findByRole("region", { name: "Custom quotes" });
    await userEvent.type(within(quotes).getByLabelText("Find a brand"), "Big");
    await userEvent.click(await within(quotes).findByRole("button", { name: "Big Chain" }));
    const form = await within(quotes).findByRole("form", { name: "Custom quote for Big Chain" });
    const monthly = within(form).getByLabelText("Monthly price ₹ (custom Big Chain)");
    await userEvent.clear(monthly);
    await userEvent.type(monthly, "12500");
    const products = within(form).getByLabelText("Products (empty = unlimited) (custom Big Chain)");
    await userEvent.type(products, "25000");
    await userEvent.type(within(form).getByLabelText("Note (who agreed what, when)"), "Signed 21 Nov");
    await userEvent.click(within(form).getByRole("button", { name: "Save quote" }));

    expect(await within(form).findByText("Big Chain's quote saved.")).toBeInTheDocument();
    const saved = body(calls.find((c) => c.url.pathname.endsWith("/brands/b-9/custom-terms") && c.init.method === "PUT")!.init);
    expect(saved).toMatchObject({ monthly_price: 1250000, product_limit: 25000, staff_limit: null, note: "Signed 21 Nov" });
  });
});

describe("operator Usage tab", () => {
  it("shows each brand's messages and AI images this month", async () => {
    routes();
    renderPlans();
    await userEvent.click(await screen.findByRole("tab", { name: "Usage" }));
    const table = await screen.findByRole("region", { name: "Usage this month" });

    const row = within(table).getByText("Big Chain").closest("tr")!;
    expect(row).toHaveTextContent("GROWTH");
    expect(row).toHaveTextContent("812 / 1,000");
    expect(row).toHaveTextContent("3 / 10");
    expect(row).toHaveTextContent("1,000 / 0");
  });
});
