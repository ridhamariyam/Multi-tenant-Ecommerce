import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Billing } from "../../api/billing";
import { AuthProvider } from "../../auth/AuthContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import BasicBilling from "./BasicBilling";
import BillingSection from "./BillingSection";

const NONE = { customer_tags: false, team_roles: false };

type Extra = { payment_due?: Billing["payment_due"]; not_paid_yet?: boolean; self_upgrade?: boolean; next_payment?: unknown; plans?: unknown[]; in_setup?: boolean; trial_days_left?: number | null; checkout_open?: boolean; is_basic?: boolean };
function billing(plan: { code: string; name: string; monthly_price: number; yearly_price: number; setup_fee: number; is_public: boolean }, sub: { status: string; end: string; setupPaid: boolean; period?: "monthly" | "yearly" }, online = true, extra: Extra = {}): Billing {
  return {
    plan: { ...plan, currency: "INR", features: NONE }, effective_plan: { ...plan, currency: "INR", features: NONE },
    subscription: { status: sub.status, billing_provider: "manual", current_period_start: "2026-12-12T00:00:00Z", current_period_end: sub.end, cancel_at_period_end: false, trial_used: true, lapsed: false, billing_period: sub.period ?? "monthly", setup_fee_paid: sub.setupPaid },
    usage: {}, limits: [], features: [], plans: [], online_billing: online, paused: false, trial_ends_at: null, trial_days_left: 7, tax_percent: "0.00", packs: [], next_payment: null,
    ...extra,
  } as unknown as Billing;
}

const show = (data: Billing) => render(<AuthProvider><MemoryRouter><BasicBilling data={data} /></MemoryRouter></AuthProvider>);

describe("Plan & billing on Basic", () => {
  it("shows a store that has not paid as private, with what to pay and no date, trial or cancel button", () => {
    const { container } = show(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: false }, true, { not_paid_yet: true }));
    expect(screen.getByRole("heading", { name: "Basic" })).toBeInTheDocument();
    expect(screen.getByText("₹799/month")).toBeInTheDocument();
    expect(screen.getByText("Not paid yet: your store is private until you pay")).toBeInTheDocument();
    expect(screen.getByText("Pay when you're ready")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/trial|19 Dec/i);
    expect(screen.queryByRole("button", { name: "Cancel plan" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pay ₹799" })).toBeInTheDocument();
    expect(screen.queryByText(/Pro/)).not.toBeInTheDocument();
    expect(screen.queryByText(/refer/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/setup/i)).not.toBeInTheDocument();
  });

  it("asks a live store for its first payment, not as one still being built", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 769900, setup_fee: 50000, is_public: true }, { status: "TRIALING", end: "2026-12-21T10:35:30Z", setupPaid: true }, true, { in_setup: true, payment_due: { kind: "first", due_at: null, pauses_at: null } }));
    expect(screen.getByText("Your first payment is due")).toBeInTheDocument();
    expect(screen.getByText("Due now")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pay ₹699" })).toBeInTheDocument();
    expect(screen.queryByText(/setup|review|21 Dec/i)).not.toBeInTheDocument();
  });

  it("lets a renewal be set up just before its due date", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 769900, setup_fee: 50000, is_public: true }, { status: "ACTIVE", end: "2099-01-23T06:00:00Z", setupPaid: true }, true, { payment_due: { kind: "soon", due_at: "2099-01-23T06:00:00Z", pauses_at: null } }));
    expect(screen.getByRole("button", { name: "Set up automatic payment" })).toBeInTheDocument();
    expect(screen.getByText(/₹699 is charged on 23 Jan 2099, not before/)).toBeInTheDocument();
    expect(screen.queryByText(/Next payment opens/)).not.toBeInTheDocument();
  });

  it.each([["autopay_failed", false], ["autopay_stopped", true]] as const)("offers to pay after a failed automatic payment only once Razorpay has stopped: %s", (kind, canPay) => {
    const data = billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 769900, setup_fee: 50000, is_public: true }, { status: "PAST_DUE", end: "2026-12-21T10:35:30Z", setupPaid: true }, true, { payment_due: { kind, due_at: "2026-12-21T10:35:30Z", pauses_at: null } });
    data.subscription!.billing_provider = "razorpay";
    show(data);
    expect(screen.queryAllByRole("button", { name: "Pay ₹699" })).toHaveLength(canPay ? 1 : 0);
  });

  it("lets a Custom-priced store pay its own price online", () => {
    show(billing({ code: "CUSTOM", name: "Custom", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: false }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: true }));
    expect(screen.getByText("₹699/month")).toBeInTheDocument();
    expect(screen.getByText("₹699", { selector: ".basic-billing-amount" })).toBeInTheDocument();
    expect(screen.queryByText(/setup/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pay ₹699" })).toBeInTheDocument();
    expect(screen.queryByText(/We'll send you a payment link/)).not.toBeInTheDocument();
  });

  it("asks a Custom-priced store to pay by the link we send when online payment is off", () => {
    show(billing({ code: "CUSTOM", name: "Custom", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: false }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: true }, false));
    expect(screen.getByText(/We'll send you a payment link on WhatsApp/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Pay/ })).not.toBeInTheDocument();
  });

  it("adds an unpaid setup fee to what is due", () => {
    show(billing({ code: "CUSTOM", name: "Custom", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: false }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: false }));
    expect(screen.getByText("₹1,199", { selector: ".basic-billing-amount" })).toBeInTheDocument();
    expect(screen.getByText("includes ₹500 one-time setup fee (non-refundable)")).toBeInTheDocument();
  });

  it("shows a paid plan as paid until its period end, priced yearly when billed yearly", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "ACTIVE", end: "2027-12-01T00:00:00Z", setupPaid: true, period: "yearly" }, false));
    expect(screen.getByText("₹8,789/year")).toBeInTheDocument();
    expect(screen.getByText("Paid until 1 Dec 2027")).toBeInTheDocument();
    expect(screen.getByText("Due on 1 Dec 2027")).toBeInTheDocument();
  });

  it("is what the Plan & billing page shows on Basic", async () => {
    mockFetch(
      route("GET", "/brand/billing", () => ok(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: false }))),
      route("GET", "/brand/referrals", () => ok({ code: "x", link: "x", referrals: [] })),
    );
    render(<AuthProvider><MemoryRouter><BillingSection /></MemoryRouter></AuthProvider>);
    expect(await screen.findByText("₹799/month")).toBeInTheDocument();
    expect(screen.queryByText(/Current plan:/)).not.toBeInTheDocument();
    expect(screen.getByText("Your plan and what's due")).toBeInTheDocument();
  });

  it("shows the amount the server will charge, tax included", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: false }, true,
      { next_payment: { plan_code: "BASIC", billing_period: "monthly", subscription_amount: 79900, setup_fee: 0, tax: 14382, total: 94282, due_at: "2026-12-19T10:35:30Z" } }));
    expect(screen.getByText("₹942.82", { selector: ".basic-billing-amount" })).toBeInTheDocument();
    expect(screen.getByText("includes ₹143.82 tax")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pay ₹942.82" })).toBeInTheDocument();
  });

  it("pays a yearly plan as yearly", async () => {
    const { calls } = mockFetch(route("POST", "/brand/billing/checkout", () => ({ status: 503, body: { success: false, error: { code: "X", message: "stop here" } } })));
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: true, period: "yearly" }));
    await userEvent.click(screen.getByRole("button", { name: "Pay ₹8,789" }));
    const post = calls.find((c) => c.url.pathname === "/api/v1/brand/billing/checkout")!;
    expect(JSON.parse(String(post.init.body))).toEqual({ plan_code: "BASIC", billing_period: "yearly" });
  });

  it("offers a running store the move to Pro, with its unused days taken off", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "ACTIVE", end: "2027-01-01T00:00:00Z", setupPaid: true }, true,
      { self_upgrade: true, plans: [{ code: "BASIC", name: "Basic", monthly_price: 79900, is_public: true }, { code: "PRO", name: "Pro", monthly_price: 169900, yearly_price: 1869900, is_public: true }] }));
    expect(screen.getByRole("button", { name: "Monthly, ₹1,699" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yearly, ₹18,699" })).toBeInTheDocument();
    // Not the older button too: it would charge the full price.
    expect(screen.queryByRole("button", { name: /Upgrade to Pro/ })).not.toBeInTheDocument();
  });

  it("shows a store whose plan has run out what Pro costs, with no setup fee, before it confirms", async () => {
    const { calls } = mockFetch(route("POST", "/brand/billing/checkout", () => ({ status: 503, body: { success: false, error: { code: "X", message: "stop here" } } })));
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: true }, { status: "PAST_DUE", end: "2020-01-01T00:00:00Z", setupPaid: true }, true,
      { self_upgrade: true, plans: [{ code: "PRO", name: "Pro", monthly_price: 149900, is_public: true }],
        upgrade: { plan_code: "PRO", billing_period: "monthly", subscription_amount: 149900, setup_fee: 0, tax: 0, total: 149900, due_at: null } } as Extra));
    await userEvent.click(screen.getByRole("button", { name: "Upgrade to Pro · ₹1,499/month" }));
    expect(calls.some((c) => c.url.pathname === "/api/v1/brand/billing/checkout")).toBe(false);
    expect(screen.queryByText(/setup/i)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Confirm and pay ₹1,499" }));
    expect(calls.some((c) => c.url.pathname === "/api/v1/brand/billing/checkout")).toBe(true);
  });

  it("with self-upgrade switched off, offers Pro only through WhatsApp", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: true }, { status: "ACTIVE", end: "2099-01-01T00:00:00Z", setupPaid: true }, true,
      { plans: [{ code: "PRO", name: "Pro", monthly_price: 149900, is_public: true }] }));
    expect(screen.queryByRole("button", { name: /Upgrade to Pro/ })).not.toBeInTheDocument();
    const link = screen.getByRole("link", { name: /Want Pro\? Message us on WhatsApp/ });
    expect(link.getAttribute("href")).toMatch(/^https:\/\/wa\.me\/919037206737\?text=/);
  });

  it("offers the WhatsApp support button, not a phone number", () => {
    show(billing({ code: "CUSTOM", name: "Custom", monthly_price: 69900, yearly_price: 699000, setup_fee: 0, is_public: false }, { status: "ACTIVE", end: "2027-01-01T00:00:00Z", setupPaid: true }, false));
    const link = screen.getByRole("link", { name: /WhatsApp support/ });
    expect(link.getAttribute("href")).toMatch(/^https:\/\/wa\.me\/919037206737\?text=/);
    expect(screen.queryByText(/Call 9037206737/)).not.toBeInTheDocument();
  });

  it("keeps a paid month closed for payment until its due date, but still offers Pro", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "ACTIVE", end: "2099-01-19T10:35:30Z", setupPaid: true }, true,
      { self_upgrade: true, plans: [{ code: "PRO", name: "Pro", monthly_price: 169900, yearly_price: 1869900, is_public: true }] }));
    expect(screen.queryByRole("button", { name: /^Pay/ })).not.toBeInTheDocument();
    expect(screen.getByText("Next payment opens on 19 Jan 2099")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Monthly, ₹1,699" })).toBeInTheDocument();
  });

  it("opens the payment on the due date", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "ACTIVE", end: "2020-01-19T10:35:30Z", setupPaid: true }));
    expect(screen.getByRole("button", { name: "Pay ₹799" })).toBeInTheDocument();
  });

  it("shows a store in setup as being built, never as a free trial, with the first month due after the review", () => {
    const data = billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: true }, { status: "TRIALING", end: "2027-01-31T14:49:30Z", setupPaid: true }, true, { in_setup: true, checkout_open: false, trial_days_left: null } as Extra);
    const { container } = show(data);
    expect(screen.getByText("In setup: we're building your store")).toBeInTheDocument();
    expect(screen.getByText("First month due after your review")).toBeInTheDocument();
    expect(screen.getByText("₹699", { selector: ".basic-billing-amount" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Pay/ })).not.toBeInTheDocument();
    expect(container.textContent).not.toMatch(/trial|31 Jan/i);
  });

  it("in setup, offers no payment and no Pro checkout even with self-upgrade on: only WhatsApp", () => {
    const pro = { code: "PRO", name: "Pro", monthly_price: 149900, yearly_price: 1499000, setup_fee: 150000, is_public: true, currency: "INR", features: {} };
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: true }, { status: "TRIALING", end: "2026-12-21T14:49:30Z", setupPaid: true }, true,
      { in_setup: true, checkout_open: false, self_upgrade: true, plans: [pro], trial_days_left: null }));
    expect(screen.getByText("First month due after your review")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Ask about Pro on WhatsApp" })).toBeInTheDocument();
  });

  it("lets a store in Review pay its first month here, to Ecommee", async () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: true }, { status: "TRIALING", end: "2026-12-21T14:49:30Z", setupPaid: true }, true,
      { in_setup: true, checkout_open: true, trial_days_left: null }));
    expect(screen.getByText(/Pay your first month here to go live/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pay ₹699" })).toBeInTheDocument();
  });

  it("hides Pay whenever the server says checkout is closed", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: true }, { status: "TRIALING", end: "2026-12-21T14:49:30Z", setupPaid: false }, true, { checkout_open: false }));
    expect(screen.queryByRole("button", { name: /Pay/ })).not.toBeInTheDocument();
  });

  it("a Basic store with coupons switched on gets this page, not the plan grid", async () => {
    mockFetch(
      route("GET", "/brand/billing", () => ok(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: true }, { status: "TRIALING", end: "2026-12-21T14:49:30Z", setupPaid: true }, true,
        { in_setup: true, checkout_open: false, is_basic: true, trial_days_left: null }))),
      route("GET", "/brand/referrals", () => ok({ code: "x", link: "x", referrals: [] })),
    );
    render(<AuthProvider><MemoryRouter><BillingSection /></MemoryRouter></AuthProvider>);
    expect(await screen.findByText("First month due after your review")).toBeInTheDocument();
    expect(screen.queryByText(/Current plan:/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Choose|Pay for|Switch to/ })).not.toBeInTheDocument();
  });
});

describe("Plan & billing in setup, not on Basic", () => {
  it("shows only the plan card: no plan grid, no packs, nothing to pay", async () => {
    const proPlan = { code: "PRO", name: "Pro", monthly_price: 149900, yearly_price: 1499000, setup_fee: 150000, is_public: true };
    const data = { ...billing(proPlan, { status: "TRIALING", end: "2026-12-28T00:00:00Z", setupPaid: true }, true, { in_setup: true, checkout_open: false, is_basic: false, trial_days_left: null }),
      plans: [{ ...proPlan, currency: "INR", features: {}, product_limit: 500, monthly_order_limit: 1000, staff_limit: 2, monthly_message_quota: 0, monthly_ai_images: 0 }],
      packs: [{ code: "MESSAGES_1000", label: "1,000 messages", kind: "message", credits: 1000, price: 39900 }] };
    mockFetch(
      route("GET", "/brand/billing", () => ok(data)),
      route("GET", "/brand/referrals", () => ok({ code: "x", link: "x", referrals: [] })),
    );
    render(<AuthProvider><MemoryRouter><BillingSection /></MemoryRouter></AuthProvider>);
    expect(await screen.findByText("In setup: the first month is paid after you review your store")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Choose|Pay for|Switch to|Buy/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Pro" })).not.toBeInTheDocument();
  });

  it("lets a paid store cancel its plan from the dashboard, then keep it again", async () => {
    const basic = { code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 0, is_public: true };
    const active = billing(basic, { status: "ACTIVE", end: "2027-01-18T00:00:00Z", setupPaid: true }, false);
    const cancelled = { ...active, subscription: { ...active.subscription!, cancel_at_period_end: true } } as Billing;
    const { calls } = mockFetch(
      route("POST", "/brand/billing/cancel", () => ok(cancelled)),
      route("POST", "/brand/billing/resume", () => ok(active)),
    );
    show(active);
    await userEvent.click(screen.getByRole("button", { name: "Cancel plan" }));
    expect(screen.getByText(/stays open until 18 Jan 2027 and no more payments are due/)).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Cancel plan" }).at(-1)!);
    expect(await screen.findByText("Cancelled: your store stays open until 18 Jan 2027, then closes")).toBeInTheDocument();
    expect(calls.some((c) => c.url.pathname === "/api/v1/brand/billing/cancel" && c.init.method === "POST")).toBe(true);
    expect(screen.queryByText(/Due on/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cancel plan" })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Keep my plan" }));
    expect(await screen.findByText("Paid until 18 Jan 2027")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel plan" })).toBeInTheDocument();
  });

  it("offers no cancel while the store is still being built", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 699000, setup_fee: 0, is_public: true }, { status: "TRIALING", end: "2027-01-18T00:00:00Z", setupPaid: true }, false, { in_setup: true }));
    expect(screen.queryByRole("button", { name: "Cancel plan" })).not.toBeInTheDocument();
  });

  it("lets an active Pro store paid by hand cancel from the dashboard too", async () => {
    const pro = billing({ code: "PRO", name: "Pro", monthly_price: 149900, yearly_price: 1499000, setup_fee: 0, is_public: true }, { status: "ACTIVE", end: "2027-01-18T00:00:00Z", setupPaid: true }, false, { is_basic: false });
    const cancelled = { ...pro, subscription: { ...pro.subscription!, cancel_at_period_end: true } } as Billing;
    mockFetch(
      route("GET", "/brand/billing", () => ok(pro)),
      route("GET", "/brand/referrals", () => ok({ code: "x", link: "x", referrals: [] })),
      route("POST", "/brand/billing/cancel", () => ok(cancelled)),
      route("POST", "/brand/billing/resume", () => ok(pro)),
    );
    render(<AuthProvider><MemoryRouter><BillingSection /></MemoryRouter></AuthProvider>);
    await userEvent.click(await screen.findByRole("button", { name: "Cancel subscription" }));
    await userEvent.click(screen.getAllByRole("button", { name: "Cancel subscription" }).at(-1)!);
    expect(await screen.findByText(/ends 18 Jan 2027, then your store pauses/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Keep my plan" }));
    expect(await screen.findByRole("button", { name: "Cancel subscription" })).toBeInTheDocument();
  });
});

describe("Plan & billing after go-live, on a month paid ahead", () => {
  const proPlan = { code: "PRO", name: "Pro", monthly_price: 149900, yearly_price: 1499000, setup_fee: 150000, is_public: true };
  const live = (opens: string | null) => {
    const base = billing(proPlan, { status: "ACTIVE", end: "2027-01-27T00:00:00Z", setupPaid: true }, true, { is_basic: false, trial_days_left: null });
    return {
      ...base, payment_opens_at: opens, checkout_open: true,
      subscription: { ...base.subscription!, billing_provider: "offline" },
      plans: [{ ...proPlan, currency: "INR", features: {}, product_limit: 500, monthly_order_limit: 1000, staff_limit: 2, monthly_message_quota: 0, monthly_ai_images: 0 }],
    } as unknown as Billing;
  };

  it("offers no Pay for Pro while the paid month runs, and says when payment opens", async () => {
    mockFetch(
      route("GET", "/brand/billing", () => ok(live("2027-01-24T00:00:00Z"))),
      route("GET", "/brand/referrals", () => ok({ code: "x", link: "x", referrals: [] })),
    );
    render(<AuthProvider><MemoryRouter><BillingSection /></MemoryRouter></AuthProvider>);
    expect(await screen.findByText(/The next payment opens on 24 Jan 2027/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Pay for Pro" })).not.toBeInTheDocument();
  });

  it("offers Pay for Pro once the payment has opened", async () => {
    mockFetch(
      route("GET", "/brand/billing", () => ok(live(null))),
      route("GET", "/brand/referrals", () => ok({ code: "x", link: "x", referrals: [] })),
    );
    render(<AuthProvider><MemoryRouter><BillingSection /></MemoryRouter></AuthProvider>);
    expect(await screen.findByRole("button", { name: "Pay for Pro" })).toBeInTheDocument();
  });
});

describe("Plan & billing before the first payment", () => {
  const plans = [
    { code: "BASIC", name: "Basic", monthly_price: 69900, yearly_price: 769900, setup_fee: 50000, is_public: true, currency: "INR", features: NONE },
    { code: "PRO", name: "Pro", monthly_price: 149900, yearly_price: 1649900, setup_fee: 50000, is_public: true, currency: "INR", features: NONE },
  ];
  const option = (code: string, period: "monthly" | "yearly") => {
    const p = plans.find((x) => x.code === code)!;
    const amount = period === "yearly" ? p.yearly_price : p.monthly_price;
    return { plan_code: code, billing_period: period, subscription_amount: amount, setup_fee: 50000, tax: 0, total: amount + 50000, due_at: null };
  };
  const chosen = (code: string, period: "monthly" | "yearly" = "monthly"): Billing => ({
    ...billing(plans[0], { status: "TRIALING", end: "2026-12-30T00:00:00Z", setupPaid: false }, true, { not_paid_yet: true, plans, next_payment: option(code, period) } as Extra),
    plan_choice: { plan_code: code, billing_period: period, options: ["BASIC", "PRO"].flatMap((c) => [option(c, "monthly"), option(c, "yearly")]) },
  } as unknown as Billing);

  it("shows the plan picked at sign-up and charges for it", async () => {
    const { calls } = mockFetch(route("POST", "/brand/billing/checkout", () => ({ status: 400, body: { success: false, error: { code: "X", message: "stop here" } } })));
    show(chosen("PRO"));
    expect(screen.getByRole("heading", { name: "Pro" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Pro" })).toBeChecked();
    expect(screen.queryByText(/Want Pro\?/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Pay ₹1,999" }));
    const sent = calls.find((c) => c.url.pathname.endsWith("/brand/billing/checkout"));
    expect(JSON.parse(String(sent?.init.body))).toEqual({ plan_code: "PRO", billing_period: "monthly" });
  });

  it("switches plan and period, and the amount follows", async () => {
    const { calls } = mockFetch(route("PUT", "/brand/billing/plan-choice", (_url, init) => {
      const body = JSON.parse(String(init.body)) as { plan_code: string; billing_period: "monthly" | "yearly" };
      return ok(chosen(body.plan_code, body.billing_period));
    }));
    show(chosen("PRO"));
    await userEvent.click(screen.getByRole("radio", { name: "Basic" }));
    expect(await screen.findByRole("button", { name: "Pay ₹1,199" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("radio", { name: "Yearly" }));
    expect(await screen.findByRole("button", { name: "Pay ₹8,199" })).toBeInTheDocument();
    expect(calls.map((c) => JSON.parse(String(c.init.body ?? "null")))).toContainEqual({ plan_code: "BASIC", billing_period: "yearly" });
  });
});
