import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../App";
import { ALL_ON, FlagsProvider } from "../flags/FlagsContext";
import { AuthProvider } from "../auth/AuthContext";
import { mockFetch, ok, profile, route } from "../test/fetchMock";
import { getBrandId, getPlatformToken, getToken, savePlatformTokens, saveTokens, setBrandId } from "../utils/storage";

const ACCOUNT = {
  id: "acc-1", email: "owner@northwind.example", name: "Nora Owner", phone: null,
  status: "ACTIVE", is_platform_admin: false, created_at: "2026-11-11T00:00:00Z",
};
const SESSION = { access_token: "platform-access", refresh_token: "platform-refresh", token_type: "bearer", expires_in: 900, account: ACCOUNT };
const STORE = {
  id: "store-1", name: "Northwind", subdomain: "northwind", url: "http://northwind.localhost:3000", theme: "luxe",
  logo_url: null, favicon_url: null, primary_color: "#123456", secondary_color: null, published: false, published_at: null,
};
const BRAND = {
  id: "brand-1", name: "Northwind", slug: "northwind", description: null, logo_url: null, contact_email: null, phone: null,
  currency: "INR", status: "ACTIVE", owner_account_id: "acc-1", created_at: "2026-11-11T00:00:00Z", updated_at: "2026-11-11T00:00:00Z",
};
const MEMBERSHIP = { membership_id: "m-1", role: "OWNER", brand: BRAND, store: STORE };
const BRAND_TOKEN = { access_token: "brand-access", token_type: "bearer", expires_in: 1800, brand_id: "brand-1", membership_id: "m-1" };
const ADMIN = profile({ role: "ADMIN", permissions: ["dashboard.view", "settings.view", "settings.manage"] });

const bearer = (init: RequestInit) => (init.headers as Record<string, string> | undefined)?.Authorization;

function renderAt(path: string) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[path]}>
        <FlagsProvider fixed={ALL_ON}><AppRoutes /></FlagsProvider>
      </MemoryRouter>
    </AuthProvider>,
  );
}

describe("merchant accounts", () => {
  it("signs in, lists the merchant's brands and opens one with a brand token", async () => {
    const { calls } = mockFetch(
      route("POST", "/platform/auth/login", () => ok(SESSION)),
      route("GET", "/brands/me", () => ok([MEMBERSHIP])),
      route("POST", "/brands/brand-1/switch", () => ok(BRAND_TOKEN)),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/store", () => ok(STORE)),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/signin");

    await userEvent.type(await screen.findByLabelText("Email"), "owner@northwind.example");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Log in" }));

    const card = (await screen.findByText("Northwind")).closest("li")!;
    expect(within(card).getByText("Owner")).toBeInTheDocument();
    expect(within(card).getByText("Not published")).toBeInTheDocument();
    await userEvent.click(within(card).getByRole("button", { name: "Manage" }));

    await waitFor(() => expect(getToken()).toBe("brand-access"));
    expect(getBrandId()).toBe("brand-1");
    expect(getPlatformToken()).toBe("platform-access");
    const me = calls.find((c) => c.url.pathname === "/api/v1/auth/me")!;
    expect(bearer(me.init)).toBe("Bearer brand-access");
    const brands = calls.find((c) => c.url.pathname === "/api/v1/brands/me")!;
    expect(bearer(brands.init)).toBe("Bearer platform-access");
    expect(await screen.findByText("Managing")).toBeInTheDocument();
  });

  it("creates the first brand and opens it straight away", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/brands/me", () => ok([])),
      route("POST", "/brands/register", () => ok({ brand: BRAND, store: STORE, token: BRAND_TOKEN })),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/store", () => ok(STORE)),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/brands");

    expect(await screen.findByRole("heading", { name: "Create your first brand" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Brand name"), "Northwind Goods");
    expect(screen.getByLabelText("Store address")).toHaveValue("northwind-goods");
    await userEvent.click(screen.getByRole("button", { name: "Create brand" }));

    await waitFor(() => expect(getToken()).toBe("brand-access"));
    const register = calls.find((c) => c.url.pathname === "/api/v1/brands/register")!;
    expect(JSON.parse(String(register.init.body))).toEqual({ name: "Northwind Goods", subdomain: "northwind-goods" });
    expect(calls.some((c) => c.url.pathname.endsWith("/switch"))).toBe(false);
  });

  it("starts the brand with the store name typed on the website's Try Basic page", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/brands/me", () => ok([])),
    );
    renderAt("/brands?store=Kochi%20Weaves");

    expect(await screen.findByLabelText("Brand name")).toHaveValue("Kochi Weaves");
    expect(screen.getByLabelText("Store address")).toHaveValue("kochi-weaves");
  });

  it("renews an expired brand token from the platform session and retries", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    saveTokens("expired-brand", null);
    setBrandId("brand-1");
    let storeCalls = 0;
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/auth/me", (_url, init) =>
        bearer(init) === "Bearer brand-access" ? ok(ADMIN) : { status: 401, body: { success: false, message: "expired" } }),
      route("POST", "/brands/brand-1/switch", (_url, init) =>
        bearer(init) === "Bearer platform-access" ? ok(BRAND_TOKEN) : { status: 401, body: {} }),
      route("GET", "/brand/store", () => { storeCalls += 1; return ok(STORE); }),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/store");

    expect(await screen.findByRole("heading", { name: "Store & branding" })).toBeInTheDocument();
    expect(getToken()).toBe("brand-access");
    expect(calls.filter((c) => c.url.pathname === "/api/v1/brands/brand-1/switch")).toHaveLength(1);
    expect(storeCalls).toBeGreaterThan(0);
  });

  it("publishes the store and adds a custom domain", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    saveTokens("brand-access", null);
    setBrandId("brand-1");
    const domains: unknown[] = [];
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/store", () => ok(STORE)),
      route("POST", "/brand/store/publish", () => ok({ ...STORE, published: true, published_at: "2026-11-11T10:00:00Z" })),
      route("GET", "/brand/domains", () => ok(domains)),
      route("POST", "/brand/domains", (_url, init) => {
        const body = JSON.parse(String(init.body));
        const created = { id: "d-1", domain: body.domain, is_primary: false, verified_at: null, verification_record: "ecomme-verify=abc123", created_at: "2026-11-11T10:00:00Z" };
        domains.push(created);
        return ok(created);
      }),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/store");

    await userEvent.click(await screen.findByRole("button", { name: "Publish store" }));
    expect(await screen.findByText("Your store is live.")).toBeInTheDocument();
    expect(screen.getByText("Live")).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Domain"), "https://Shop.Northwind.example/");
    await userEvent.click(screen.getByRole("button", { name: "Add domain" }));

    expect(await screen.findByText("ecomme-verify=abc123")).toBeInTheDocument();
    expect(screen.getByText("northwind.localhost")).toBeInTheDocument();
    const add = calls.find((c) => c.url.pathname === "/api/v1/brand/domains" && c.init.method === "POST")!;
    expect(JSON.parse(String(add.init.body))).toEqual({ domain: "shop.northwind.example", is_primary: false });
  });

  it("adds a teammate with the platform session", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    saveTokens("brand-access", null);
    setBrandId("brand-1");
    const members: { id: string; account_id: string; email: string; name: string | null; role: string; status: string; created_at: string }[] = [{ id: "m-1", account_id: "acc-1", email: ACCOUNT.email, name: ACCOUNT.name, role: "OWNER", status: "ACTIVE", created_at: "2026-11-11T00:00:00Z" }];
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/store", () => ok(STORE)),
      route("GET", "/brands/brand-1/members", () => ok(members)),
      route("POST", "/brands/brand-1/members", (_url, init) => {
        const body = JSON.parse(String(init.body));
        const added = { id: "m-2", account_id: "acc-2", email: body.email, name: null, role: body.role, status: "ACTIVE", created_at: "2026-11-11T00:00:00Z" };
        members.push(added);
        return ok(added);
      }),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/team");

    expect(await screen.findByText("Nora Owner (you)")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Email"), "packer@northwind.example");
    await userEvent.selectOptions(screen.getByLabelText("Role"), "ORDER_MANAGER");
    await userEvent.click(screen.getByRole("button", { name: "Add to team" }));

    expect((await screen.findAllByText("packer@northwind.example")).length).toBeGreaterThan(0);
    expect(screen.getByRole("combobox", { name: "Role for packer@northwind.example" })).toHaveValue("ORDER_MANAGER");
    const add = calls.find((c) => c.url.pathname === "/api/v1/brands/brand-1/members" && c.init.method === "POST")!;
    expect(bearer(add.init)).toBe("Bearer platform-access");
  });

  it("hides store settings from a per-store login", async () => {
    mockFetch(
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    saveTokens("legacy-access", "legacy-refresh");
    renderAt("/store");

    expect(await screen.findByText("Store settings are managed by signing in with a merchant account.")).toBeInTheDocument();
  });
});

describe("password reset", () => {
  it("asks for a link without revealing whether the account exists", async () => {
    const { calls } = mockFetch(route("POST", "/platform/auth/password/forgot", () => ok(null)));
    renderAt("/forgot-password");

    await userEvent.type(screen.getByLabelText("Email"), "owner@brand.example");
    await userEvent.click(screen.getByRole("button", { name: "Send reset link" }));

    expect(await screen.findByText(/If an account uses that email/)).toBeInTheDocument();
    expect(JSON.parse(String(calls[0].init.body))).toEqual({ email: "owner@brand.example" });
  });

  it("sets a new password from the emailed token", async () => {
    const { calls } = mockFetch(route("POST", "/platform/auth/password/reset", () => ok(null)));
    renderAt("/reset-password?token=abc123token");

    await userEvent.type(screen.getByLabelText("New password"), "brand-new-pass");
    await userEvent.click(screen.getByRole("button", { name: "Set new password" }));

    expect(await screen.findByText(/Password changed/)).toBeInTheDocument();
    expect(JSON.parse(String(calls[0].init.body))).toEqual({ token: "abc123token", password: "brand-new-pass" });
  });
});

// Requirement 2026-12-08 (launch catalogue): Basic ₹699 / Growth ₹1,499 / Pro ₹2,999, yearly = 10 months, ₹500 setup fee,
// prices final (no GST added while the plan tax setting is 0%). Since 22 Dec 2026 there is no free trial.
const ALL = ["custom_domains", "lookbooks", "shiprocket", "email_campaigns", "abandoned_cart_emails", "review_request_emails",
  "phone_otp", "sheets_export", "gst_cod_reports", "customer_tags", "team_roles", "audit_log", "ai_studio"];
const PLAN = (code: string, name: string, price: number, products: number | null, full: boolean) => ({
  code, name, monthly_price: price, yearly_price: price * 10, setup_fee: 50000, currency: "INR",
  product_limit: products, staff_limit: full ? 10 : 1, published_look_limit: full ? null : 2,
  monthly_message_quota: full ? 2000 : 0, monthly_ai_images: full ? 50 : 0, monthly_order_limit: full ? null : 100,
  features: Object.fromEntries(ALL.map((f) => [f, full || f === "custom_domains" || f === "lookbooks"])),
  is_active: true, is_public: true,
});
const BASIC = PLAN("BASIC", "Basic", 69900, 50, false);
const PRO = PLAN("PRO", "Pro", 299900, 5000, true);
const UNPAID = { status: "TRIALING", billing_provider: "manual", billing_period: "monthly", setup_fee_paid: false, current_period_start: "2026-11-18T00:00:00Z", current_period_end: "2026-11-25T00:00:00Z", cancel_at_period_end: false, trial_used: true, lapsed: false };
const LIMITS = (plan: typeof BASIC) => [
  { key: "products", label: "products", used: 3, limit: plan.product_limit },
  { key: "staff", label: "staff logins", used: 1, limit: plan.staff_limit },
  { key: "published_looks", label: "published lookbooks", used: 1, limit: plan.published_look_limit },
  { key: "messages", label: "messages a month", used: 0, limit: 0 },
  { key: "ai_images", label: "AI images a month", used: 0, limit: 0 },
  { key: "orders", label: "orders a month", used: 0, limit: plan.monthly_order_limit, soft: true },
];
const FEATURE_INFO = ALL.map((key) => ({ key, label: key.replace(/_/g, " "), description: "" }));
const billing = (plan = BASIC, extra: Record<string, unknown> = {}) => ({
  plan, effective_plan: plan, subscription: UNPAID,
  usage: { products: 3, staff: 1, published_looks: 1, messages: 0, ai_images: 0 }, limits: LIMITS(plan), features: FEATURE_INFO,
  plans: [BASIC, PRO], online_billing: true,
  paused: false, not_paid_yet: true, trial_ends_at: null, trial_days_left: null, tax_percent: "0.00", ...extra,
});

function signInBrand() {
  saveTokens("brand-access", null);
  setBrandId("brand-1");
  savePlatformTokens("platform-access", "platform-refresh");
}

describe("plan & billing", () => {
  it("shows Basic as not paid yet, final prices, and pays for Pro through Razorpay", async () => {
    signInBrand();
    const opened: Record<string, unknown>[] = [];
    (window as unknown as { Razorpay: unknown }).Razorpay = class {
      constructor(private options: Record<string, unknown>) { opened.push(options); }
      on() {}
      open() {
        (this.options.handler as (r: unknown) => void)({ razorpay_payment_id: "pay_1", razorpay_subscription_id: "sub_1", razorpay_signature: "sig" });
      }
    };
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/billing", () => ok(billing())),
      route("POST", "/brand/billing/checkout", () => ok({ subscription_id: "sub_1", key_id: "rzp_test_Plat", plan_code: "PRO", plan_name: "Pro", amount: 299900, amount_before_tax: 299900, currency: "INR", trial_days: 0, first_charge_at: "2026-11-25T00:00:00Z" })),
      route("POST", "/brand/billing/confirm", () => ok(billing(PRO, { not_paid_yet: false, subscription: { ...UNPAID, billing_provider: "razorpay" } }))),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/billing");

    expect(await screen.findByRole("heading", { name: "Current plan: Basic" })).toBeInTheDocument();
    expect(screen.getByText(/Not paid yet/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/trial|days? left/i);
    expect(screen.getByText("Products").nextSibling).toHaveTextContent("3 / 50");
    expect(screen.getByText("Published lookbooks").nextSibling).toHaveTextContent("1 / 2");
    const basic = screen.getByRole("region", { name: "Basic" });
    expect(basic).toHaveTextContent(/699\.00\/month/);
    expect(basic).not.toHaveTextContent(/GST/);
    expect(within(basic).getByText("or ₹6,990.00/year · ₹500.00 one-time setup")).toBeInTheDocument();
    expect(screen.getByText(/Prices are final: no tax is added/)).toBeInTheDocument();
    expect(within(basic).getByRole("button", { name: "Pay for Basic" })).toBeInTheDocument();
    const pro = screen.getByRole("region", { name: "Pro" });
    await userEvent.click(within(pro).getByRole("button", { name: "Choose Pro" }));

    expect(await screen.findByText("You're on Pro.")).toBeInTheDocument();
    expect(opened[0]).toMatchObject({ key: "rzp_test_Plat", subscription_id: "sub_1" });
    const confirm = calls.find((c) => c.url.pathname === "/api/v1/brand/billing/confirm")!;
    expect(JSON.parse(String(confirm.init.body))).toEqual({ razorpay_payment_id: "pay_1", razorpay_subscription_id: "sub_1", razorpay_signature: "sig" });
    expect(screen.getByRole("heading", { name: "Current plan: Pro" })).toBeInTheDocument();
    expect(screen.getByText(/first payment on 25 Nov 2026/)).toBeInTheDocument();
    delete (window as unknown as { Razorpay?: unknown }).Razorpay;
  });

  it("shows an upgrade banner, not a block, when the brand is over its monthly orders", async () => {
    signInBrand();
    const over = billing(BASIC, {
      not_paid_yet: false,
      subscription: { ...UNPAID, status: "ACTIVE" },
      order_limit: { used: 101, limit: 100, plan_name: "Basic", upgrade_plan: "GROWTH", upgrade_plan_name: "Growth" },
    });
    mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/billing", () => ok(over)),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/billing");

    expect(await screen.findByText(/You.ve reached your plan.s 100 orders this month: upgrade to Growth/)).toBeInTheDocument();
    expect(screen.getByText(/Every order is still being accepted/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Basic" })).toHaveTextContent("100 orders a month");
    expect(screen.getByRole("region", { name: "Pro" })).toHaveTextContent("Unlimited orders a month");
  });

  it("puts a paused brand's screens behind 'choose a plan' but keeps orders open", async () => {
    signInBrand();
    const paused = billing(BASIC, { paused: true, not_paid_yet: false, subscription: { ...UNPAID, status: "CANCELLED", lapsed: true } });
    mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/billing", () => ok(paused)),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
      route("GET", /\/api\/v1\/catalogue\//, () => ok([])),
    );
    renderAt("/products");

    expect(await screen.findByRole("heading", { name: "Choose a plan to reopen your store" })).toBeInTheDocument();
    expect(screen.getByText(/Your plan has ended/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See plans" })).toHaveAttribute("href", expect.stringContaining("/billing"));
    await userEvent.click(screen.getByRole("link", { name: "Orders" }));
    expect(await screen.findByText(/Your store is paused/)).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Choose a plan to reopen your store" })).not.toBeInTheDocument();
  });
});

describe("setup checklist and courier account", () => {
  const ITEMS = [
    { key: "products", group: "Catalogue", title: "At least one live product", detail: "Add products.", done: false, required: true, path: "/products" },
    { key: "payments", group: "Payments", title: "Online payments (Razorpay)", detail: "Connect Razorpay.", done: true, required: true, path: "/integrations" },
    { key: "shiprocket", group: "Delivery", title: "Courier account (Shiprocket)", detail: "Connect Shiprocket.", done: false, required: false, path: "/delivery" },
  ];

  it("lists what is missing with a link to each screen", async () => {
    signInBrand();
    mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/billing", () => ok(billing())),
      route("GET", "/brand/setup", () => ok({ items: ITEMS, required_done: 1, required_total: 2, ready_to_sell: false })),
    );
    renderAt("/setup");

    expect(await screen.findByText("1 of 2 required steps done")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Set up: At least one live product" })).toHaveAttribute("href", expect.stringContaining("/products"));
    expect(screen.getByRole("link", { name: "Review: Online payments (Razorpay)" })).toBeInTheDocument();
    expect(screen.getByText("Recommended")).toBeInTheDocument();
  });

  it("connects the brand's own Shiprocket API user and shows its webhook", async () => {
    signInBrand();
    const connected = { connected: true, provider: "SHIPROCKET", api_email: "api@brand.example", verified_at: "2026-11-12T00:00:00Z", webhook_url: "https://store.example/api/v1/courier-webhooks/tracking/brand-1", webhook_token: "tok_abc123", uses_platform_account: false };
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/auth/me", () => ok(ADMIN)),
      route("GET", "/brand/billing", () => ok(billing())),
      route("GET", "/admin/shipping/provider/account", () => ok({ connected: false, provider: "SHIPROCKET", api_email: null, verified_at: null, webhook_url: null, webhook_token: null, uses_platform_account: false })),
      route("PUT", "/admin/shipping/provider/account", () => ok(connected)),
      route("GET", "/admin/shipping/provider", () => ok({ is_enabled: false, credentials_configured: false, webhook_configured: false, pickup_location: null, pickup_postcode: null, fallback_email: null, package_defaults: null, updated_at: null })),
      route("GET", "/admin/shipping", () => ok({ shipping_amount: "100.00", free_shipping_minimum: "999.00", is_active: true, min_delivery_days: 2, max_delivery_days: 5, restrict_to_listed_pincodes: false })),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/delivery");

    const panel = await screen.findByRole("region", { name: "Shiprocket account" });
    await userEvent.type(within(panel).getByLabelText("API user email"), "api@brand.example");
    await userEvent.type(within(panel).getByLabelText("API user password"), "s3cret");
    await userEvent.click(within(panel).getByRole("button", { name: "Connect Shiprocket" }));

    expect(await within(panel).findByText("tok_abc123")).toBeInTheDocument();
    expect(within(panel).getByText(/courier-webhooks\/tracking\/brand-1/)).toBeInTheDocument();
    const put = calls.find((c) => c.init.method === "PUT" && c.url.pathname.endsWith("/provider/account"))!;
    expect(JSON.parse(String(put.init.body))).toEqual({ api_email: "api@brand.example", api_password: "s3cret" });
  });

  it("shows the account's phone on Profile and saves an edited name and phone", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    saveTokens("brand-access", null);
    setBrandId("brand-1");
    const withPhone = { ...ACCOUNT, phone: "+91 90000 11111" };
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(withPhone)),
      route("PATCH", "/platform/auth/me", (_url, init) => ok({ ...withPhone, ...JSON.parse(String(init.body)) })),
      route("GET", "/auth/me", () => ok({ ...ADMIN, phone: null })),
      route("GET", "/brand/store", () => ok(STORE)),
      route("GET", /\/api\/v1\/admin\//, () => ok([])),
    );
    renderAt("/profile");

    const fields = await screen.findByText("Phone");
    await waitFor(() => expect(fields.nextElementSibling).toHaveTextContent("+91 90000 11111"));
    const name = await screen.findByLabelText("Name");
    await userEvent.clear(name);
    await userEvent.type(name, "Alzam Ibrahim");
    const phone = screen.getByLabelText("Phone (WhatsApp)");
    await userEvent.clear(phone);
    await userEvent.type(phone, "9037206737");
    await userEvent.click(screen.getByRole("button", { name: "Save profile" }));

    expect(await screen.findByText("Profile saved.")).toBeInTheDocument();
    const patch = calls.find((c) => c.init.method === "PATCH")!;
    expect(JSON.parse(String(patch.init.body))).toEqual({ name: "Alzam Ibrahim", phone: "9037206737" });
    expect(fields.nextElementSibling).toHaveTextContent("9037206737");
  });

  it("offers no second brand to the owner of a Basic brand", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/brands/me", () => ok([{ ...MEMBERSHIP, basic: true }])),
    );
    renderAt("/brands");

    expect(await screen.findByText("Northwind")).toBeInTheDocument();
    expect(screen.getByText("Basic includes one store.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "+ Create another brand" })).not.toBeInTheDocument();
  });

  it("still offers another brand when no owned brand is Basic", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/brands/me", () => ok([{ ...MEMBERSHIP, basic: false }])),
    );
    renderAt("/brands");
    expect(await screen.findByRole("button", { name: "+ Create another brand" })).toBeInTheDocument();
  });
});
