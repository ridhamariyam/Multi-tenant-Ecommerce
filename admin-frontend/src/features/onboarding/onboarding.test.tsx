import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../../App";
import { AuthProvider } from "../../auth/AuthContext";
import { P } from "../../auth/permissions";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { mockFetch, ok, profile, route } from "../../test/fetchMock";
import { clearAllSessions, savePlatformTokens, saveTokens, setBrandId } from "../../utils/storage";

const paid = vi.hoisted(() => ({ next: { kind: "paid", razorpay_order_id: "order_1", razorpay_payment_id: "pay_1", razorpay_signature: "sig" } as Record<string, string> }));
vi.mock("../billing/razorpayCheckout", () => ({ payOrder: vi.fn(async () => paid.next), authorizeSubscription: vi.fn() }));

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

function show(path: string, signupOpen = true) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[path]}>
        <FlagsProvider fixed={{ ...ALL_ON, public_signup: signupOpen }}><AppRoutes /></FlagsProvider>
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
    expect(screen.getByText(/we're building your store/i)).toBeInTheDocument();
    expect(screen.queryByRole("navigation", { name: "Admin sections" })).not.toBeInTheDocument();
  });

  it("shows the preview and takes change requests while the store is still with the team", async () => {
    const stages = ["REGISTERED", "SETUP_FEE_PAID", "IN_SETUP", "REVIEW", "FIRST_PAYMENT", "LIVE"].map((key) => ({ key, label: key }));
    const mocked = brandOpen(
      application("SUBMITTED"),
      route("GET", "/brand/lifecycle", () => ok({
        stage: "REVIEW", stage_label: "Review", stages, setup_started_at: null, setup_deadline: null, deadline_days_left: null, free_revisions: 1, revisions_used: 0,
        review_at: null, first_paid_at: null, live_at: null, build_price: null, preview_url: "https://x.ecommee.online/?preview=t", first_payment_done: true,
        paused: false, razorpay_connected: false, razorpay_help_open: false, domain_request_open: false, change_requests: [], support_whatsapp: "919999999999",
      })),
      route("POST", "/brand/change-requests", () => ok({ id: "c1" })),
    );
    show("/orders");
    expect(await screen.findByRole("link", { name: "Preview your store" })).toHaveAttribute("href", "https://x.ecommee.online/?preview=t");
    expect(screen.queryByText(/pay the first month/)).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("What would you like changed?"), "Bigger logo");
    await userEvent.click(screen.getByRole("button", { name: "Request a change" }));
    expect(await screen.findByText("Change request sent.")).toBeInTheDocument();
    expect(mocked.calls.some((c) => c.url.pathname.endsWith("/brand/change-requests"))).toBe(true);
  });

  it("sends a client whose details need changes back to the steps, with the team's note", async () => {
    brandOpen(application("CHANGES_REQUESTED", COMPLETE, { review_note: "Please upload a clearer logo." }));
    show("/");
    expect(await screen.findByText("Please upload a clearer logo.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Look" })).toBeInTheDocument();
  });

  it("lets an owner with unfinished details into the console, with a way back to the steps", async () => {
    brandOpen(application("DRAFT", { shop: COMPLETE.shop }, { missing: ["Look: upload your logo"] }));
    show("/orders");
    expect(await screen.findByRole("navigation", { name: "Admin sections" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Finish them" })).toHaveAttribute("href", "/start");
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
    expect(screen.getByText(/Register free\. Pay when you're ready\./)).toBeInTheDocument();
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

  it("says the brand is registered, then opens the dashboard", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    let registered = false;
    let saved: unknown = null;
    mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/brands/me", () => ok(registered ? [{ membership_id: "m1", role: "OWNER", basic: true, brand: { id: "brand-9", name: "Asha Boutique" }, store: null }] : [])),
      route("POST", "/brands/register", () => {
        registered = true;
        return ok({ brand: { id: "brand-9", name: "Asha Boutique" }, store: { name: "Asha Boutique", subdomain: "asha" }, token: { access_token: "brand-access" } });
      }),
      route("GET", "/auth/me", () => ok(profile({ role: "ADMIN", permissions: Object.values(P), tenant_id: "brand-9" }))),
      route("GET", "/brand/application", () => ok(saved)),
      route("PUT", "/brand/application", () => {
        saved = application("DRAFT", { shop: { town: "", instagram: "" } }, { missing: ["Look: upload your logo"] });
        return ok(saved);
      }),
      route("GET", "/brand/billing", () => ok(BILLING)),
      (_url, init) => ((init.method ?? "GET") === "GET" ? ok([]) : undefined),
    );
    show("/start");
    await screen.findByRole("heading", { name: "Your shop" });
    await userEvent.type(screen.getByLabelText("Store name"), "Asha Boutique");
    await userEvent.type(screen.getByLabelText(/Web address/), "asha");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));

    expect(await screen.findByRole("heading", { name: "Asha Boutique is registered" })).toBeInTheDocument();
    expect(screen.getByText("asha.ecommee.online")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/Opening your dashboard in \d second/);
    await userEvent.click(screen.getByRole("button", { name: "Go to my dashboard" }));
    expect(await screen.findByRole("navigation", { name: "Admin sections" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Finish them" })).toHaveAttribute("href", "/start");
  });

  it("saves the plan picked on the website with the new store, before the other steps", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    let registered = false;
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
      route("GET", "/brands/me", () => ok(registered ? [{ membership_id: "m1", role: "OWNER", basic: true, brand: { id: "brand-9", name: "Asha Boutique" }, store: null }] : [])),
      route("POST", "/brands/register", () => {
        registered = true;
        return ok({ brand: { id: "brand-9", name: "Asha Boutique" }, store: { name: "Asha Boutique", subdomain: "asha" }, token: { access_token: "brand-access" } });
      }),
      route("GET", "/auth/me", () => ok(profile({ role: "ADMIN", permissions: Object.values(P), tenant_id: "brand-9" }))),
      route("GET", "/brand/application", () => ok(null)),
      route("PUT", "/brand/application", () => ok(application("DRAFT", { shop: { town: "", instagram: "" } }, { plan_code: "PRO" }))),
      route("GET", "/brand/billing", () => ok(BILLING)),
      (_url, init) => ((init.method ?? "GET") === "GET" ? ok([]) : undefined),
    );
    show("/start?plan=pro");
    await screen.findByRole("heading", { name: "Your shop" });
    await userEvent.type(screen.getByLabelText("Store name"), "Asha Boutique");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await screen.findByRole("heading", { name: "Asha Boutique is registered" });
    const saved = calls.find((c) => c.init.method === "PUT" && c.url.pathname.endsWith("/brand/application"));
    expect(JSON.parse(String(saved?.init.body))).toMatchObject({ plan_code: "PRO" });
    sessionStorage.clear();
  });

  it("can skip the remaining details once the store exists", async () => {
    brandOpen(application("DRAFT", { shop: COMPLETE.shop }, { missing: ["Look: upload your logo"] }));
    show("/start");
    await screen.findByRole("heading", { name: "Look" });
    await userEvent.click(screen.getByRole("button", { name: "Skip for now" }));
    expect(await screen.findByRole("navigation", { name: "Admin sections" })).toBeInTheDocument();
  });

  it("needs a photo, name and price for each product", async () => {
    brandOpen(application("DRAFT", { shop: COMPLETE.shop, look: COMPLETE.look, catalogue: { categories: ["Shirts"], products: [] } }, { missing: ["Products: add at least 3 products"] }));
    show("/start");
    await screen.findByRole("heading", { name: "Products" });
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Add at least 3 products, each with a photo, name and price.")).toBeInTheDocument();
  });

  it("shows the setup fee and first month to pay today, and sends for review when online payment is off", async () => {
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
    expect(screen.getByText("₹1,199", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByText(/₹500 one-time setup \+ ₹699 first month, which starts the day your store goes live\. Then ₹699\/month/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Yearly (save ₹1,398 a year)" }));
    expect(screen.getByText("₹7,490", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByText(/₹500 one-time setup \+ ₹6,990 first year/)).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: /Pro ₹16,990\/year/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Monthly" }));
    await userEvent.click(screen.getByRole("button", { name: "Send for review" }));
    expect(await screen.findByRole("heading", { name: "Your brand is registered" })).toBeInTheDocument();
    await waitFor(() => expect(mocked.calls.some((c) => c.url.pathname.endsWith("/brand/application/submit"))).toBe(true));
    const saved = mocked.calls.find((c) => (c.init.method ?? "GET") === "PUT");
    expect(JSON.parse(String(saved?.init.body))).toMatchObject({ plan_code: "BASIC", billing_period: "monthly" });
    expect(within(document.body).getAllByText(/WhatsApp/).length).toBeGreaterThan(0);
  });

  it("leaves out a setup fee the team already recorded as paid", async () => {
    const paid = { ...BILLING, subscription: { status: "TRIALING", billing_period: "monthly", setup_fee_paid: true } };
    brandOpen(application("DRAFT"), route("GET", "/brand/billing", () => ok(paid)));
    show("/start");
    await screen.findByRole("heading", { name: "Plan & pay" });
    await userEvent.click(await screen.findByRole("radio", { name: /Basic/ }));

    expect(screen.getByText("₹0", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByText(/Setup fee and first month already paid/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send for review" })).toBeInTheDocument();
  });

  it("with online payment on, takes the setup fee and first month in one payment, then sends for review", async () => {
    const mocked = brandOpen(
      application("DRAFT"),
      route("GET", "/brand/billing", () => ok({ ...BILLING, online_billing: true })),
      route("PUT", "/brand/application", () => ok(application("DRAFT"))),
      route("POST", "/brand/billing/setup-fee/checkout", () => ok({ order_id: "order_1", key_id: "rzp_live_x", amount: 119900, currency: "INR", plan_code: "BASIC", label: "Basic: one-time setup + first month" })),
      route("POST", "/brand/billing/setup-fee/confirm", () => ok(BILLING)),
      route("POST", "/brand/application/submit", () => ok(application("SUBMITTED"))),
    );
    show("/start");
    await screen.findByRole("heading", { name: "Plan & pay" });
    await userEvent.click(await screen.findByRole("radio", { name: /Basic/ }));
    await userEvent.click(screen.getByRole("button", { name: "Pay ₹1,199" }));

    await waitFor(() => expect(mocked.calls.some((c) => c.url.pathname.endsWith("/brand/application/submit"))).toBe(true));
    const paths = mocked.calls.filter((c) => (c.init.method ?? "GET") === "POST").map((c) => c.url.pathname.replace(/.*\/api\/v1/, ""));
    expect(paths).toEqual(["/brand/billing/setup-fee/checkout", "/brand/billing/setup-fee/confirm", "/brand/application/submit"]);
    const started = mocked.calls.find((c) => c.url.pathname.endsWith("/setup-fee/checkout"));
    expect(JSON.parse(String(started?.init.body))).toEqual({ plan_code: "BASIC", billing_period: "monthly" });
    expect(mocked.calls.some((c) => c.url.pathname.endsWith("/brand/billing/checkout"))).toBe(false);
  });

  it("says to choose a plan when none is picked", async () => {
    brandOpen(application("DRAFT", COMPLETE, { plan_code: null }));
    show("/start");
    await screen.findByRole("heading", { name: "Plan & pay" });
    await screen.findByRole("radio", { name: /Basic/ });
    await userEvent.click(screen.getByRole("button", { name: "Choose a plan" }));
    expect(await screen.findByText("Choose Basic or Pro first.")).toBeInTheDocument();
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
      open() { (this.options.handler as (r: unknown) => void)({ razorpay_payment_id: "pay_1", razorpay_order_id: "order_1", razorpay_signature: "sig" }); }
    };
    let submits = 0;
    const mocked = brandOpen(
      application("DRAFT", COMPLETE, { missing: ["Plan & pay: choose Basic or Pro"], plan_code: null }),
      route("GET", "/brand/billing", () => ok({ ...BILLING, online_billing: true })),
      route("PUT", "/brand/application", () => ok(application("DRAFT"))),
      route("POST", "/brand/billing/setup-fee/checkout", () => ok({ order_id: "order_1", key_id: "rzp_test_Plat", amount: 119900, currency: "INR", plan_code: "BASIC", label: "Basic: one-time setup + first month" })),
      route("POST", "/brand/billing/setup-fee/confirm", () => ok(BILLING)),
      route("POST", "/brand/application/submit", () => (++submits === 1 ? { status: 500, body: { success: false, message: "Server busy" } } : ok(application("SUBMITTED")))),
    );
    show("/start");
    await userEvent.click(await screen.findByRole("radio", { name: /Basic/ }));
    await userEvent.click(screen.getByRole("button", { name: "Pay ₹1,199" }));
    expect(await screen.findByText(/Server busy/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Send for review" }));
    expect(await screen.findByRole("heading", { name: "Your brand is registered" })).toBeInTheDocument();
    expect(mocked.calls.filter((c) => c.url.pathname.endsWith("/setup-fee/checkout"))).toHaveLength(1);
    expect(mocked.calls.some((c) => c.url.pathname.endsWith("/brand/billing/checkout"))).toBe(false);
    delete (window as unknown as { Razorpay?: unknown }).Razorpay;
  });
});

describe("Sign-up closed", () => {
  const signedOut = () => mockFetch((_url, init) => ((init.method ?? "GET") === "GET" ? { status: 401, body: { success: false, error: { code: "AUTH", message: "no" } } } : undefined));
  const chat = async () => decodeURIComponent((await screen.findByRole("link", { name: "Talk to us on WhatsApp" })).getAttribute("href")!);

  it("the old sign-up addresses say the team sets stores up, with the plan and partner code in the message", async () => {
    signedOut();
    show("/register?plan=pro&partner=epabc1234", false);
    expect(await screen.findByRole("heading", { name: "Stores are set up by our team" })).toBeInTheDocument();
    expect(await chat()).toContain("on the Pro plan.\nPartner code: EPABC1234");
    expect(screen.queryByLabelText("Password")).not.toBeInTheDocument();
  });

  it("the login page has no sign-up", async () => {
    signedOut();
    show("/signin", false);
    expect(await screen.findByRole("heading", { name: "Log in" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: /sign up/i })).not.toBeInTheDocument();
  });

  it("someone who had started carries on with their details", async () => {
    brandOpen(application("DRAFT", { shop: COMPLETE.shop, look: COMPLETE.look }, { missing: ["Products: add at least 3 products"] }));
    show("/start", false);
    expect(await screen.findByRole("heading", { name: "Products" })).toBeInTheDocument();
  });

  it("an account with no store yet can still make its first one", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    mockFetch(route("GET", "/platform/auth/me", () => ok(ACCOUNT)), route("GET", "/brands/me", () => ok([])));
    show("/brands", false);
    expect(await screen.findByRole("button", { name: "Create brand" })).toBeInTheDocument();
  });

  it("an owner cannot create another brand, and is shown who to ask", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    const store = { url: "https://camaleon.example", published: true };
    mockFetch(route("GET", "/platform/auth/me", () => ok(ACCOUNT)), route("GET", "/brands/me", () => ok([{ membership_id: "m0", role: "OWNER", basic: false, brand: { id: "brand-1", name: "Camaleon", status: "ACTIVE" }, store }])));
    show("/brands", false);
    expect(await chat()).toContain("I would like another store.");
    expect(screen.queryByRole("button", { name: /Create/ })).not.toBeInTheDocument();
  });
});
