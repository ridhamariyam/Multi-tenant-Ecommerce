import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Billing } from "../../api/billing";
import PlanGate, { PlanContext } from "./PlanGate";

function billing(extra: Partial<Billing> & { setupPaid: boolean }): Billing {
  const { setupPaid, ...rest } = extra;
  return {
    plan: null, effective_plan: null, usage: {}, limits: [], features: [], plans: [], online_billing: true,
    paused: false, in_setup: false, not_paid_yet: false, trial_ends_at: null, trial_days_left: null, tax_percent: "0.00",
    packs: [], pack_credits: {}, payments: [], next_payment: null, order_limit: null,
    subscription: {
      status: "TRIALING", billing_provider: "manual", billing_period: "monthly", current_period_start: "2026-12-14T00:00:00Z",
      current_period_end: "2026-12-21T14:49:30Z", cancel_at_period_end: false, trial_used: true, lapsed: false, setup_fee_paid: setupPaid,
    },
    ...rest,
  } as unknown as Billing;
}

const show = (data: Billing) =>
  render(
    <MemoryRouter initialEntries={["/products"]}>
      <PlanContext.Provider value={{ billing: data, ready: true, refresh: () => undefined }}>
        <PlanGate><p>page</p></PlanGate>
      </PlanContext.Provider>
    </MemoryRouter>,
  );

describe("The console's plan banner", () => {
  it("tells a store in setup that it is being built, with no trial countdown", () => {
    const { container } = show(billing({ setupPaid: true, in_setup: true }));
    expect(screen.getByText("Your store is being set up. You'll review it before paying the first month.")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/trial/i);
    expect(screen.queryByRole("link", { name: "Choose a plan" })).not.toBeInTheDocument();
  });

  it("does not ask for a first month that is already paid", () => {
    show(billing({ setupPaid: true, in_setup: true, first_month_prepaid: true }));
    expect(screen.getByText("Your store is being set up. Your first month is paid and starts the day it goes live.")).toBeInTheDocument();
    expect(screen.queryByText(/before paying the first month/)).not.toBeInTheDocument();
  });

  it("tells a store that has not paid that it is private, with no countdown and the page still open", () => {
    const { container } = show(billing({ setupPaid: false, not_paid_yet: true }));
    expect(screen.getByText("Your store is private until you choose a plan and pay. Pay when you're ready.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Choose a plan" })).toHaveAttribute("href", "/billing");
    expect(screen.getByText("page")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/trial|days? left/i);
  });

  const next = { plan_code: "BASIC", billing_period: "monthly", subscription_amount: 69900, setup_fee: 0, tax: 0, total: 69900, due_at: null } as Billing["next_payment"];

  it("asks a live store for its first payment instead of saying it is being set up", () => {
    show(billing({ setupPaid: true, in_setup: true, next_payment: next, payment_due: { kind: "first", due_at: null, pauses_at: null } }));
    expect(screen.getByText("Your first payment of ₹699 is due. Pay now to keep your store running.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Pay now" })).toHaveAttribute("href", "/billing");
    expect(screen.queryByText(/being set up/)).not.toBeInTheDocument();
    expect(screen.getByText("page")).toBeInTheDocument();
  });

  it("does not call a live store private when it has paid nothing yet", () => {
    show(billing({ setupPaid: false, not_paid_yet: true, next_payment: next, payment_due: { kind: "first", due_at: null, pauses_at: null } }));
    expect(screen.queryByText(/private/)).not.toBeInTheDocument();
  });

  it("says a renewal is coming, and that nothing is charged early", () => {
    show(billing({ setupPaid: true, next_payment: next, payment_due: { kind: "soon", due_at: "2027-01-23T06:00:00Z", pauses_at: null } }));
    expect(screen.getByRole("status")).toHaveTextContent("Your payment of ₹699 is due on 23 Jan 2027. Set up automatic payment now; nothing is charged before that day.");
    expect(screen.getByRole("link", { name: "Set up payment" })).toBeInTheDocument();
  });

  it("warns about a late payment, with the pause date only if the store pauses by itself", () => {
    const { unmount } = show(billing({ setupPaid: true, next_payment: next, payment_due: { kind: "late", due_at: "2027-01-23T06:00:00Z", pauses_at: "2027-01-30T06:00:00Z" } }));
    expect(screen.getByRole("alert")).toHaveTextContent("Your payment of ₹699 was due on 23 Jan 2027. Pay by 30 Jan 2027 to keep your store open.");
    unmount();
    show(billing({ setupPaid: true, next_payment: next, payment_due: { kind: "late", due_at: "2027-01-23T06:00:00Z", pauses_at: null } }));
    expect(screen.getByRole("alert")).not.toHaveTextContent(/Pay by/);
  });

  it("explains a failed automatic payment without offering to pay a second time", () => {
    show(billing({ setupPaid: true, next_payment: next, payment_due: { kind: "autopay_failed", due_at: "2027-01-23T06:00:00Z", pauses_at: "2027-01-30T06:00:00Z" } }));
    expect(screen.getByRole("alert")).toHaveTextContent("Your automatic payment didn't go through.");
    expect(screen.getByRole("link", { name: "See details" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Pay now" })).not.toBeInTheDocument();
  });

  it("never suggests closing to a store that is never paused automatically", () => {
    const first = show(billing({ setupPaid: true, in_setup: true, next_payment: next, payment_due: { kind: "first", due_at: null, pauses_at: null, never_pauses: true } }));
    expect(first.container.querySelector(".plan-banner span")!.textContent).toBe("Your first payment of ₹699 is due.");
    expect(screen.getByRole("link", { name: "Pay now" })).toBeInTheDocument();
    first.unmount();
    const late = show(billing({ setupPaid: true, next_payment: next, payment_due: { kind: "late", due_at: "2027-01-23T06:00:00Z", pauses_at: null, never_pauses: true } }));
    expect(late.container.querySelector(".plan-banner span")!.textContent).toBe("Your payment of ₹699 was due on 23 Jan 2027.");
    expect(screen.getByRole("link", { name: "Pay now" })).toBeInTheDocument();
  });

  it("asks for the payment once Razorpay has stopped retrying", () => {
    const { container } = show(billing({ setupPaid: true, next_payment: next, payment_due: { kind: "autopay_stopped", due_at: "2027-01-23T06:00:00Z", pauses_at: "2027-01-30T06:00:00Z" } }));
    expect(container.querySelector(".plan-banner span")!.textContent).toBe("Your automatic payment didn't go through. Please pay ₹699 now.");
    expect(screen.getByRole("link", { name: "Pay now" })).toHaveAttribute("href", "/billing");
  });

  it("says nothing when nothing is due", () => {
    show(billing({ setupPaid: true, next_payment: next, payment_due: null }));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
