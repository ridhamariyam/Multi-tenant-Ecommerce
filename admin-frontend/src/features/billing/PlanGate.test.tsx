import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import type { Billing } from "../../api/billing";
import PlanGate, { PlanContext } from "./PlanGate";

function billing(extra: Partial<Billing> & { setupPaid: boolean }): Billing {
  const { setupPaid, ...rest } = extra;
  return {
    plan: null, effective_plan: null, usage: {}, limits: [], features: [], plans: [], online_billing: true,
    paused: false, in_setup: false, trial_ends_at: "2026-12-21T14:49:30Z", trial_days_left: 4, tax_percent: "0.00",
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
    const { container } = show(billing({ setupPaid: true, in_setup: true, trial_ends_at: null, trial_days_left: null }));
    expect(screen.getByText("Your store is being set up. You'll review it before paying the first month.")).toBeInTheDocument();
    expect(container.textContent).not.toMatch(/trial/i);
    expect(screen.queryByRole("link", { name: "Choose a plan" })).not.toBeInTheDocument();
  });

  it("keeps the trial countdown for a self-registered store that has not paid a setup fee", () => {
    show(billing({ setupPaid: false }));
    expect(screen.getByText(/4 days left in your free trial/)).toBeInTheDocument();
    expect(screen.queryByText(/being set up/)).not.toBeInTheDocument();
  });
});
