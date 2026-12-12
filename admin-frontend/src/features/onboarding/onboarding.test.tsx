import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import { AppRoutes } from "../../App";
import { AuthProvider } from "../../auth/AuthContext";
import { P } from "../../auth/permissions";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { mockFetch, ok, profile, route } from "../../test/fetchMock";
import { clearAllSessions, savePlatformTokens, saveTokens, setBrandId } from "../../utils/storage";

const ACCOUNT = { id: "acc-1", email: "alzam@x.example", name: "Alzam Ibrahim", phone: "+918281326707", status: "ACTIVE", is_platform_admin: false, created_at: "2026-12-12T00:00:00Z" };
const product = (n: number) => ({ name: `Shirt ${n}`, price: 799, photo_url: `https://cdn.example.com/p${n}.jpg`, category: "Shirts" });
const COMPLETE = {
  shop: { town: "Konni", instagram: "" },
  look: { logo_url: "https://cdn.example.com/logo.png", color: "#5F259F", tagline: "Style", about: "Since 2013." },
  catalogue: { categories: ["Shirts"], products: [product(1), product(2), product(3)] },
  delivery: { area: "All of Kerala", charge: 100, days: "5 days", cod: false, returns: "No returns or exchanges", address: "Konni", support_whatsapp: "", razorpay_ready: true },
};
function application(status: string, answers: Record<string, unknown> = COMPLETE, extra: Record<string, unknown> = {}) {
  return { status, answers, plan_code: "BASIC", billing_period: "monthly", review_note: null, submitted_at: null, live_at: null, missing: [], product_limit: 5, ...extra };
}
const PLANS = [
  { code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, currency: "INR", is_public: true, features: {} },
  { code: "PRO", name: "Pro", monthly_price: 169900, yearly_price: 1699000, setup_fee: 99900, currency: "INR", is_public: true, features: {} },
];
const BILLING = { plans: PLANS, online_billing: false, plan: null, effective_plan: null, subscription: null, usage: {}, limits: [], features: [], paused: false, trial_ends_at: null, trial_days_left: null, tax_percent: "0.00", packs: [] };

function show(path: string) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[path]}>
        <FlagsProvider fixed={ALL_ON}><AppRoutes /></FlagsProvider>
      </MemoryRouter>
    </AuthProvider>,
  );
}

/** A signed-in owner with their brand open and this sign-up on file. */
function brandOpen(app: unknown, ...more: Parameters<typeof mockFetch>) {
  savePlatformTokens("platform-access", "platform-refresh");
  saveTokens("a", "r");
  setBrandId("brand-1");
  return mockFetch(
    ...more,
    route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
    route("GET", "/auth/me", () => ok(profile({ role: "ADMIN", permissions: Object.values(P) }))),
    route("GET", "/brand/application", () => ok(app)),
    route("GET", "/brand/billing", () => ok(BILLING)),
    route("GET", "/brands/me", () => ok([{ membership_id: "m0", role: "OWNER", basic: true, brand: { id: "brand-1", name: "Camaleon" }, store: null }])),
    (_url, init) => ((init.method ?? "GET") === "GET" ? ok([]) : undefined),
  );
}

afterEach(() => clearAllSessions());

describe("Review gate", () => {
  it("shows the in-review page on every console page while the sign-up is with the team", async () => {
    brandOpen(application("SUBMITTED"));
    show("/orders");
    expect(await screen.findByRole("heading", { name: "Your brand is registered" })).toBeInTheDocument();
    expect(screen.getByText(/It's in review and we're making your store live/)).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Admin sections" })).not.toBeInTheDocument();
  });

  it("sends a client whose details need changes back to the steps, with the team's note", async () => {
    brandOpen(application("CHANGES_REQUESTED", COMPLETE, { review_note: "Please upload a clearer logo." }));
    show("/");
    expect(await screen.findByText("Please upload a clearer logo.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Look" })).toBeInTheDocument();
  });

  it("leaves brands that did not sign up here alone", async () => {
    brandOpen(null);
    show("/orders");
    expect(await screen.findByRole("navigation", { name: "Admin sections" })).toBeInTheDocument();
    expect(screen.queryByText("Your brand is registered")).not.toBeInTheDocument();
  });
});

describe("Start your store", () => {
  it("starts with the owner's details and won't go on without them", async () => {
    mockFetch((_url, init) => ((init.method ?? "GET") === "GET" ? { status: 401, body: { success: false, error: { code: "AUTH", message: "no" } } } : undefined));
    show("/start");
    expect(await screen.findByRole("heading", { name: "You" })).toBeInTheDocument();
    expect(screen.getByText("Step 1 of 6")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Enter your name.")).toBeInTheDocument();
    expect(screen.getByText("Enter your WhatsApp number.")).toBeInTheDocument();
  });

  it("the old sign-up page leads here", async () => {
    mockFetch((_url, init) => ((init.method ?? "GET") === "GET" ? { status: 401, body: { success: false, error: { code: "AUTH", message: "no" } } } : undefined));
    show("/register");
    expect(await screen.findByRole("heading", { name: "You" })).toBeInTheDocument();
  });

  it("carries on at the first unfinished step", async () => {
    brandOpen(application("DRAFT", { shop: COMPLETE.shop, look: COMPLETE.look }, { missing: ["Products: add at least 3 products"] }));
    show("/start");
    expect(await screen.findByRole("heading", { name: "Products" })).toBeInTheDocument();
    expect(screen.getByText("Step 4 of 6")).toBeInTheDocument();
  });

  it("needs a photo, name and price for each product", async () => {
    brandOpen(application("DRAFT", { shop: COMPLETE.shop, look: COMPLETE.look, catalogue: { categories: ["Shirts"], products: [] } }, { missing: ["Products: add at least 3 products"] }));
    show("/start");
    await screen.findByRole("heading", { name: "Products" });
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Add at least 3 products, each with a photo, name and price.")).toBeInTheDocument();
  });

  it("shows what the first payment is, and sends for review when online payment is off", async () => {
    const mocked = brandOpen(
      application("DRAFT"),
      route("PUT", "/brand/application", () => ok(application("DRAFT"))),
      route("POST", "/brand/application/submit", () => ok(application("SUBMITTED"))),
    );
    show("/start");
    const step = await screen.findByRole("heading", { name: "Plan & pay" });
    expect(step).toBeInTheDocument();
    const basic = await screen.findByRole("radio", { name: /Basic/ });
    await userEvent.click(basic);
    expect(screen.getByText("₹1,199")).toBeInTheDocument();
    expect(screen.getByText(/₹699 plan \+ ₹500 one-time setup/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send for review" }));
    expect(await screen.findByRole("heading", { name: "Your brand is registered" })).toBeInTheDocument();
    await waitFor(() => expect(mocked.calls.some((c) => c.url.pathname.endsWith("/brand/application/submit"))).toBe(true));
    const saved = mocked.calls.find((c) => (c.init.method ?? "GET") === "PUT");
    expect(JSON.parse(String(saved?.init.body))).toMatchObject({ plan_code: "BASIC", billing_period: "monthly" });
    expect(within(document.body).getByText(/WhatsApp/)).toBeInTheDocument();
  });
  it("sends a paid sign-up again without asking to pay again", async () => {
    const waiting = application("CHANGES_REQUESTED", COMPLETE, { paid: true, missing: ["Plan & pay: choose Basic or Pro"], plan_code: null });
    const mocked = brandOpen(
      waiting,
      route("GET", "/brand/billing", () => ok({ ...BILLING, online_billing: true })),
      route("PUT", "/brand/application", () => ok(application("CHANGES_REQUESTED", COMPLETE, { paid: true }))),
      route("POST", "/brand/application/submit", () => ok(application("SUBMITTED", COMPLETE, { paid: true }))),
    );
    show("/start");
    await screen.findByRole("heading", { name: "Plan & pay" });
    await userEvent.click(await screen.findByRole("radio", { name: /Basic/ }));
    await userEvent.click(screen.getByRole("button", { name: "Send for review" }));
    expect(await screen.findByRole("heading", { name: "Your brand is registered" })).toBeInTheDocument();
    expect(mocked.calls.some((c) => c.url.pathname.endsWith("/brand/billing/checkout"))).toBe(false);
  });

  it("after paying, a failed send can be tried again without paying twice", async () => {
    (window as unknown as { Razorpay: unknown }).Razorpay = class {
      constructor(private options: Record<string, unknown>) {}
      on() {}
      open() { (this.options.handler as (r: unknown) => void)({ razorpay_payment_id: "pay_1", razorpay_subscription_id: "sub_1", razorpay_signature: "sig" }); }
    };
    let submits = 0;
    const mocked = brandOpen(
      application("DRAFT", COMPLETE, { missing: ["Plan & pay: choose Basic or Pro"], plan_code: null }),
      route("GET", "/brand/billing", () => ok({ ...BILLING, online_billing: true })),
      route("PUT", "/brand/application", () => ok(application("DRAFT"))),
      route("POST", "/brand/billing/checkout", () => ok({ subscription_id: "sub_1", key_id: "rzp_test_Plat", plan_code: "BASIC", plan_name: "Basic", amount: 119900, amount_before_tax: 119900, currency: "INR", trial_days: 0, first_charge_at: null })),
      route("POST", "/brand/billing/confirm", () => ok({ ...BILLING, online_billing: true })),
      route("POST", "/brand/application/submit", () => (++submits === 1 ? { status: 500, body: { success: false, message: "Server busy" } } : ok(application("SUBMITTED")))),
    );
    show("/start");
    await userEvent.click(await screen.findByRole("radio", { name: /Basic/ }));
    await userEvent.click(screen.getByRole("button", { name: "Pay ₹1,199" }));
    expect(await screen.findByText(/Server busy/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send for review" }));
    expect(await screen.findByRole("heading", { name: "Your brand is registered" })).toBeInTheDocument();
    expect(mocked.calls.filter((c) => c.url.pathname.endsWith("/brand/billing/checkout"))).toHaveLength(1);
    delete (window as unknown as { Razorpay?: unknown }).Razorpay;
  });
});
