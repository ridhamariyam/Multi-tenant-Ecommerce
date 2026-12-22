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
});
