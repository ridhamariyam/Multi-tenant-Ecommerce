import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Billing } from "../../api/billing";
import MeteredUsage from "./MeteredUsage";

const PACKS = [
  { code: "MESSAGES_1000", label: "1,000 messages", kind: "message" as const, credits: 1000, price: 39900 },
  { code: "AI_IMAGES_50", label: "50 AI images", kind: "ai_image" as const, credits: 50, price: 99900 },
];

function billing(messages: [number, number | null], images: [number, number | null], extra: Partial<Billing> = {}): Billing {
  return {
    plan: null, effective_plan: null, paused: false, trial_ends_at: null, trial_days_left: null, tax_percent: "0.00",
    subscription: { status: "ACTIVE", billing_provider: "manual", billing_period: "monthly", setup_fee_paid: true, current_period_start: "", current_period_end: "", cancel_at_period_end: false, trial_used: true, lapsed: false },
    usage: { products: 0, photos: 0, staff: 1, published_looks: 0, messages: messages[0], ai_images: images[0], orders: 0 },
    limits: [
      { key: "messages", label: "messages a month", used: messages[0], limit: messages[1], soft: false },
      { key: "ai_images", label: "AI images a month", used: images[0], limit: images[1], soft: false },
    ],
    features: [], plans: [], online_billing: true, packs: PACKS, pack_credits: { message: 0, ai_image: 0 }, ...extra,
  };
}

describe("usage bars", () => {
  it("shows use against the allowance with no warning under 80%", () => {
    render(<MeteredUsage data={billing([500, 1000], [2, 10])} busy={false} onBuy={() => undefined} />);
    const messages = screen.getByTestId("meter-messages");

    expect(messages).toHaveTextContent("500 / 1,000 this month");
    expect(within(messages).getByRole("progressbar")).toHaveAttribute("aria-valuenow", "50");
    expect(within(messages).queryByRole("status")).not.toBeInTheDocument();
  });

  it("warns at 80% and at 100%", () => {
    render(<MeteredUsage data={billing([800, 1000], [10, 10])} busy={false} onBuy={() => undefined} />);

    expect(within(screen.getByTestId("meter-messages")).getByRole("status")).toHaveTextContent("used 80%");
    expect(within(screen.getByTestId("meter-ai_images")).getByRole("alert")).toHaveTextContent("used all of this month");
  });

  it("does not call a used-up allowance blocked while pack credits remain", () => {
    render(<MeteredUsage data={billing([1000, 1000], [0, 10], { pack_credits: { message: 300, ai_image: 0 } })} busy={false} onBuy={() => undefined} />);
    const messages = screen.getByTestId("meter-messages");

    expect(messages).toHaveTextContent("300 pack credits left");
    expect(within(messages).queryByRole("alert")).not.toBeInTheDocument();
  });

  it("buys the right pack", async () => {
    const onBuy = vi.fn();
    render(<MeteredUsage data={billing([1000, 1000], [0, 10])} busy={false} onBuy={onBuy} />);

    await userEvent.click(screen.getByRole("button", { name: "Buy pack: 1,000 messages for ₹399" }));

    expect(onBuy).toHaveBeenCalledWith(PACKS[0]);
  });

  it("offers no packs before the first payment, when there are no messages or images", () => {
    const trial = billing([0, 0], [0, 0]);
    trial.subscription = { ...trial.subscription!, status: "TRIALING" };
    render(<MeteredUsage data={trial} busy={false} onBuy={() => undefined} />);

    expect(screen.getByText("Messages and AI images start with a paid plan.")).toBeInTheDocument();
    for (const button of screen.getAllByRole("button")) expect(button).toBeDisabled();
  });
});
