import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { clearAllSessions } from "../../utils/storage";
import { payOrder } from "../billing/razorpayCheckout";
import CodConfirmation from "../orders/CodConfirmation";
import Assistant from "./Assistant";
import WhatsApp from "./WhatsApp";

vi.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ merchant: { email: "o@x.example" } }), useOptionalAuth: () => null }));
vi.mock("../billing/razorpayCheckout", () => ({ payOrder: vi.fn(), authorizeSubscription: vi.fn() }));

const SETTINGS = { order_updates: false, cod_confirmation: false, cart_reminders: false, daily_summary: false };
const overview = (extra: Record<string, unknown> = {}) => ({
  available: true, sending: true, daily_summary_available: true, settings: SETTINGS,
  messages: { balance: 4000, daily_limit: 1000, low_balance: 5000, sent_today: 12, included: { order: { total: 2000, used: 500, left: 1500 }, offer: { total: 200, used: 200, left: 0 } }, prices: { order: 20, offer: 120 }, min_top_up: 20000, running_low: true },
  ...extra,
});
const DRAFT = { id: "c1", name: "Onam", body: "20% off", audience: "ALL", status: "DRAFT", recipients: 0, sent_at: null, created_at: "2026-12-23T06:00:00Z", results: null };
const base = () => [
  route("GET", "/brand/whatsapp/messages", () => ok([])),
  route("GET", "/brand/whatsapp/campaigns", () => ok([])),
  route("GET", "/brand/whatsapp", () => ok(overview())),
];

beforeEach(() => clearAllSessions());
afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

describe("WhatsApp messages", () => {
  it("shows what is left, the price after that, and a low balance", async () => {
    mockFetch(...base());
    render(<WhatsApp />);
    expect(await screen.findByText(/1,500 of 2,000 left this month, then ₹0.20 each/)).toBeInTheDocument();
    expect(screen.getByText(/0 of 200 left this month, then ₹1.20 each/)).toBeInTheDocument();
    expect(screen.getByText("₹40")).toBeInTheDocument();
    expect(screen.getByText("Running low")).toBeInTheDocument();
    expect(screen.queryByText(/isn't connected yet/)).toBeNull();
  });

  it("saves one choice at a time", async () => {
    const { calls } = mockFetch(...base(), route("PUT", "/brand/whatsapp/settings", () => ok(overview())));
    render(<WhatsApp />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Order updates/ }));
    await screen.findByText("Saved");
    expect(calls.filter((c) => c.init.method === "PUT").map((c) => JSON.parse(String(c.init.body)))).toEqual([{ order_updates: true }]);
  });

  it("adds money only from ₹200, and says so when the payment window is closed", async () => {
    mockFetch(...base(), route("POST", "/brand/whatsapp/top-up", () => ok({ order_id: "o1", key_id: "k", amount: 20000, currency: "INR", label: "WhatsApp messages" })));
    vi.mocked(payOrder).mockResolvedValue({ kind: "dismissed" });
    render(<WhatsApp />);
    const amount = await screen.findByLabelText("Amount to add in rupees");
    await userEvent.clear(amount);
    await userEvent.type(amount, "199");
    expect(screen.getByRole("button", { name: "Add money" })).toBeDisabled();
    await userEvent.clear(amount);
    await userEvent.type(amount, "200");
    await userEvent.click(screen.getByRole("button", { name: "Add ₹200" }));
    expect(await screen.findByText("Payment window closed. Nothing was paid.")).toBeInTheDocument();
  });

  it("shows how many messages an offer takes before anything is sent", async () => {
    const sent = vi.fn(() => ok({ ...DRAFT, status: "QUEUED" }));
    mockFetch(
      route("GET", "/brand/whatsapp/campaigns/cost", () => ok({ messages: 30, included: 0, charge: 3600, balance: 4000, enough: true, daily_limit: 1000, days: 1 })),
      route("POST", "/brand/whatsapp/campaigns/c1/send", sent),
      route("POST", "/brand/whatsapp/campaigns", () => ok(DRAFT)),
      ...base(),
    );
    render(<WhatsApp />);
    await userEvent.type(await screen.findByLabelText(/Name, only you see it/), "Onam");
    await userEvent.type(screen.getByLabelText(/Your message/), "20% off");
    await userEvent.click(screen.getByRole("button", { name: /See how many/ }));
    expect(await screen.findByText("30 messages")).toBeInTheDocument();
    expect(screen.getByText(/₹36 from your wallet/)).toBeInTheDocument();
    expect(sent).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("button", { name: "Send now" }));
    await waitFor(() => expect(sent).toHaveBeenCalledTimes(1));
  });

  it("can't send an offer the wallet doesn't cover", async () => {
    mockFetch(
      route("GET", "/brand/whatsapp/campaigns/cost", () => ok({ messages: 300, included: 0, charge: 36000, balance: 4000, enough: false, daily_limit: 100, days: 3 })),
      route("GET", "/brand/whatsapp/messages", () => ok([])),
      route("GET", "/brand/whatsapp/campaigns", () => ok([DRAFT])),
      route("GET", "/brand/whatsapp", () => ok(overview())),
    );
    render(<WhatsApp />);
    await userEvent.click(await screen.findByRole("button", { name: "Check and send" }));
    expect(await screen.findByText(/Add money above first/)).toBeInTheDocument();
    expect(screen.getByText(/about 3 days/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send now" })).toBeDisabled();
  });
});

describe("the assistant", () => {
  it("asks, and shows how many questions are left", async () => {
    let asked = false;
    mockFetch(
      route("POST", "/brand/assistant", () => { asked = true; return ok({ answer: "₹1,998", left: 99 }); }),
      route("GET", "/brand/assistant", () => ok({ limit: 100, left: asked ? 99 : 100, questions: asked ? [{ id: "q", question: "What is running low?", answer: "Nothing is running low.", at: "2026-12-23T06:00:00Z" }] : [] })),
    );
    render(<Assistant />);
    expect(await screen.findByText(/100 of 100 questions left/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "What is running low?" }));
    expect(await screen.findByText("Nothing is running low.")).toBeInTheDocument();
    expect(screen.getByText(/99 of 100/)).toBeInTheDocument();
  });
});

describe("cash order confirmation", () => {
  it("shows nothing for an order that was never asked about", () => {
    const { container, rerender } = render(<CodConfirmation value={null} />);
    expect(container).toBeEmptyDOMElement();
    rerender(<CodConfirmation value="NOT_CONFIRMED" />);
    expect(screen.getByText("Not confirmed")).toBeInTheDocument();
  });
});
