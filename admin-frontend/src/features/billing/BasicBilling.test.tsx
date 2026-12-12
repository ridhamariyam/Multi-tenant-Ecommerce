import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Billing } from "../../api/billing";
import { AuthProvider } from "../../auth/AuthContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import BasicBilling from "./BasicBilling";
import BillingSection from "./BillingSection";

const NONE = { lookbooks: false, team_roles: false };

function billing(plan: { code: string; name: string; monthly_price: number; yearly_price: number; setup_fee: number; is_public: boolean }, sub: { status: string; end: string; setupPaid: boolean; period?: "monthly" | "yearly" }, online = true): Billing {
  return {
    plan: { ...plan, currency: "INR", features: NONE }, effective_plan: { ...plan, currency: "INR", features: NONE },
    subscription: { status: sub.status, billing_provider: "manual", current_period_start: "2026-12-12T00:00:00Z", current_period_end: sub.end, cancel_at_period_end: false, trial_used: true, lapsed: false, billing_period: sub.period ?? "monthly", setup_fee_paid: sub.setupPaid },
    usage: {}, limits: [], features: [], plans: [{ code: "PRO", name: "Pro" }], online_billing: online, paused: false, trial_ends_at: null, trial_days_left: 7, tax_percent: "0.00", packs: [],
  } as unknown as Billing;
}

const show = (data: Billing) => render(<AuthProvider><MemoryRouter><BasicBilling data={data} /></MemoryRouter></AuthProvider>);

describe("Plan & billing on Basic", () => {
  it("shows only the plan, the trial end and what is due, with a Pay button", () => {
    show(billing({ code: "BASIC", name: "Basic", monthly_price: 79900, yearly_price: 878900, setup_fee: 0, is_public: true }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: false }));
    expect(screen.getByRole("heading", { name: "Basic" })).toBeInTheDocument();
    expect(screen.getByText("₹799/month")).toBeInTheDocument();
    expect(screen.getByText("Free trial until 19 Dec 2026")).toBeInTheDocument();
    expect(screen.getByText("Due on 19 Dec 2026")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pay ₹799" })).toBeInTheDocument();
    expect(screen.queryByText("Pro")).not.toBeInTheDocument();
    expect(screen.queryByText(/refer/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/setup/i)).not.toBeInTheDocument();
  });

  it("asks a Custom-priced store to pay by the link we send", () => {
    show(billing({ code: "CUSTOM", name: "Custom", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: false }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: true }));
    expect(screen.getByText("₹699/month")).toBeInTheDocument();
    expect(screen.getByText("₹699", { selector: ".basic-billing-amount" })).toBeInTheDocument();
    expect(screen.queryByText(/setup/i)).not.toBeInTheDocument();
    expect(screen.getByText(/We'll send you a payment link on WhatsApp/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Pay/ })).not.toBeInTheDocument();
  });

  it("adds an unpaid setup fee to what is due", () => {
    show(billing({ code: "CUSTOM", name: "Custom", monthly_price: 69900, yearly_price: 699000, setup_fee: 50000, is_public: false }, { status: "TRIALING", end: "2026-12-19T10:35:30Z", setupPaid: false }));
    expect(screen.getByText("₹1,199", { selector: ".basic-billing-amount" })).toBeInTheDocument();
    expect(screen.getByText("includes ₹500 one-time setup")).toBeInTheDocument();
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
});
