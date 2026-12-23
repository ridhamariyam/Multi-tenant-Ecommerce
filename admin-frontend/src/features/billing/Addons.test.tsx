import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Billing } from "../../api/billing";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { clearAllSessions } from "../../utils/storage";
import Addons from "./Addons";
import ProLock from "./ProLock";
import PlanGate, { PlanContext } from "./PlanGate";
import { authorizeSubscription, payOrder } from "./razorpayCheckout";

vi.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ merchant: { email: "o@x.example" } }), useOptionalAuth: () => null }));
vi.mock("./razorpayCheckout", () => ({ payOrder: vi.fn(), authorizeSubscription: vi.fn() }));

const PRO = { code: "PRO", name: "Pro", monthly_price: 149900, yearly_price: 1649900, is_public: true };
const LOGIN = { key: "staff_login", name: "Extra staff login", text: "One more person can sign in", most: 1, quantity: 0, next_quantity: 0, paid_until: null as string | null, offered: true };
const ACCOUNTS = { ...LOGIN, key: "customer_accounts", name: "Customer accounts", text: "Shoppers sign in" };
const DOMAIN = { included: false, price: 49900, note: "You buy the domain yourself." };
const PREVIEW = {
  kind: "extras", plan_name: "Basic", billing_period: "monthly", lines: [{ label: "Extra staff login, until 20 Jan 2027", amount: 12400 }],
  credit: 0, tax: 0, pay_now: 12400, recurring: 94800, next_at: "2027-01-20T06:00:00Z", needs_approval: true,
};
const CHECKOUT = { subscription_id: "sub_new", key_id: "rzp_test_x", plan_name: "Basic" };
const SIGNED = { kind: "paid" as const, razorpay_payment_id: "pay_1", razorpay_subscription_id: "sub_new", razorpay_signature: "sig" };

const billing = (extra: Record<string, unknown> = {}, sub: Record<string, unknown> = {}) => ({
  plan: { code: "BASIC", name: "Basic" }, plans: [PRO], online_billing: true, paused: false, in_setup: false, not_paid_yet: false, self_upgrade: true, payment_due: null,
  subscription: { status: "ACTIVE", billing_provider: "razorpay", billing_period: "monthly", cancel_at_period_end: false, current_period_end: "2027-01-20T06:00:00Z", ...sub },
  extras: { items: [LOGIN, ACCOUNTS], price: 24900, basic_limit: true }, once: null, ...extra,
}) as unknown as Billing;
const show = (data: Billing, onChange = vi.fn()) => { render(<Addons data={data} onChange={onChange} />); return onChange; };
const sent = (calls: { url: URL; init: RequestInit }[], path: string) => calls.filter((c) => c.url.pathname.endsWith(path)).map((c) => JSON.parse(String(c.init.body ?? "null")));

beforeEach(() => vi.clearAllMocks());
afterEach(() => clearAllSessions());

describe("extras beside the plan", () => {
  it("shows the cost first, then takes the client's approval, then saves", async () => {
    vi.mocked(authorizeSubscription).mockResolvedValue(SIGNED);
    const after = billing();
    const { calls } = mockFetch(
      route("POST", "/brand/billing/change/preview", () => ok(PREVIEW)),
      route("POST", "/brand/billing/change", () => ok({ checkout: CHECKOUT, billing: null })),
      route("POST", "/brand/billing/confirm", () => ok(after)),
    );
    const onChange = show(billing());
    expect(screen.getByText(/₹249 a month each, on the same bill as your plan. Basic can have one./)).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Add" })[0]);
    const cost = await screen.findByRole("region", { name: "Add Extra staff login" });
    expect(cost).toHaveTextContent("To pay today₹124");
    expect(cost).toHaveTextContent("From 20 Jan 2027: ₹948 a month.");
    expect(cost).toHaveTextContent("you never pay both");
    expect(authorizeSubscription).not.toHaveBeenCalled();
    await userEvent.click(within(cost).getByRole("button", { name: "Continue and pay ₹124" }));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(after));
    // The amounts shown are sent back only so the server can refuse if they have changed.
    expect(sent(calls, "/billing/change")).toEqual([{ extras: { staff_login: 1, customer_accounts: 0 }, pay_now: 12400, recurring: 94800 }]);
    expect(sent(calls, "/billing/confirm")[0]).not.toHaveProperty("kind");
  });

  it("changes nothing when the payment window is closed", async () => {
    vi.mocked(authorizeSubscription).mockResolvedValue({ kind: "dismissed" });
    const { calls } = mockFetch(
      route("POST", "/brand/billing/change/preview", () => ok(PREVIEW)),
      route("POST", "/brand/billing/change", () => ok({ checkout: CHECKOUT, billing: null })),
    );
    const onChange = show(billing());
    await userEvent.click(screen.getAllByRole("button", { name: "Add" })[0]);
    await userEvent.click(await screen.findByRole("button", { name: "Continue and pay ₹124" }));
    expect(await screen.findByText(/Nothing has changed: your plan and payment stay as they were/)).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();
    expect(calls.some((c) => c.url.pathname.endsWith("/confirm"))).toBe(false);
  });

  it("lets Basic have one only, and removes it without a payment on a plan paid by hand", async () => {
    const after = billing();
    mockFetch(
      route("POST", "/brand/billing/change/preview", () => ok({ ...PREVIEW, lines: [], pay_now: 0, recurring: 69900, needs_approval: false })),
      route("POST", "/brand/billing/change", () => ok({ checkout: null, billing: after })),
    );
    const onChange = show(billing({ extras: { items: [{ ...LOGIN, quantity: 1, next_quantity: 1 }, ACCOUNTS], price: 24900, basic_limit: true } }, { billing_provider: "offline" }));
    expect(screen.queryByRole("button", { name: /^Add/ })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    await userEvent.click(await screen.findByRole("button", { name: "Save" }));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(after));
    expect(authorizeSubscription).not.toHaveBeenCalled();
  });

  it("says when a removed extra ends", () => {
    show(billing({ extras: { items: [{ ...LOGIN, quantity: 1, next_quantity: 0, paid_until: "2027-01-20T06:00:00Z" }], price: 24900, basic_limit: true } }));
    expect(screen.getByText("Ends on 20 Jan 2027")).toBeInTheDocument();
  });

  it.each([
    ["overdue", { payment_due: { kind: "renewal", due_at: null, pauses_at: null } }, {}],
    ["cancelled", {}, { cancel_at_period_end: true }],
    ["not live", { in_setup: true }, {}],
  ])("offers no change while the plan is %s", (_name, extra, sub) => {
    show(billing(extra, sub));
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("shows nothing at all while everything is switched off", () => {
    const { container } = render(<Addons data={billing({ extras: null, once: null, self_upgrade: false })} onChange={vi.fn()} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe("moving to Pro", () => {
  it("shows the unused days taken off before anything is paid", async () => {
    const { calls } = mockFetch(route("POST", "/brand/billing/change/preview", () => ok({
      ...PREVIEW, kind: "upgrade", plan_name: "Pro", credit: 35000, pay_now: 114900, recurring: 149900,
      lines: [{ label: "First month of Pro", amount: 149900 }, { label: "Your unused days on Basic", amount: -35000 }],
    })));
    show(billing());
    await userEvent.click(screen.getByRole("button", { name: "Monthly, ₹1,499" }));
    const cost = await screen.findByRole("region", { name: "Move to Pro" });
    expect(cost).toHaveTextContent("Your unused days on Basic− ₹350");
    expect(cost).toHaveTextContent("To pay today₹1,149");
    expect(sent(calls, "/preview")).toEqual([{ upgrade: "monthly" }]);
    await userEvent.click(within(cost).getByRole("button", { name: "Go back" }));
    expect(screen.getByRole("button", { name: "Yearly, ₹16,499" })).toBeInTheDocument();
  });
});

describe("paid once", () => {
  const once = { domain: DOMAIN, level: "default", level_name: "Default", levels: [{ key: "classic", name: "Classic", description: "A richer page", amount: 50000 }] };

  it("sells a template level and an own domain at the server's price", async () => {
    vi.mocked(payOrder).mockResolvedValue({ kind: "paid", razorpay_payment_id: "pay_2", razorpay_order_id: "order_2", razorpay_signature: "sig" });
    const after = billing();
    const { calls } = mockFetch(
      route("POST", "/brand/charges/template", () => ok({ order_id: "order_2", key_id: "rzp_test_x", amount: 50000, currency: "INR", label: "Classic template" })),
      route("POST", "/brand/charges/confirm", () => ok({ paid: true })),
      route("GET", "/brand/billing", () => ok(after)),
    );
    const onChange = show(billing({ once }));
    expect(screen.getByText(/₹499 once to connect it, no monthly fee. You buy the domain yourself./)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Pay ₹500" }));
    await waitFor(() => expect(onChange).toHaveBeenCalledWith(after));
    expect(sent(calls, "/charges/template")).toEqual([{ level: "classic" }]);
    expect(vi.mocked(payOrder).mock.calls[0][0]).toMatchObject({ orderId: "order_2", amount: 50000 });
  });

  it("doesn't sell a domain that is included", () => {
    show(billing({ once: { ...once, domain: { ...DOMAIN, included: true } } }));
    expect(screen.queryByText("Your own domain")).not.toBeInTheDocument();
  });

  it("points a locked Own domain page on Basic to the ₹499 option, and no other page", () => {
    const at = (feature: string) => render(
      <MemoryRouter><PlanContext.Provider value={{ billing: billing({ once }), ready: true, refresh: () => undefined }}><ProLock title="T" description="D" feature={feature} /></PlanContext.Provider></MemoryRouter>,
    );
    const { unmount } = at("reports");
    expect(screen.queryByText(/₹499/)).not.toBeInTheDocument();
    unmount();
    at("custom_domains");
    expect(screen.getByText(/connect your own domain for ₹499, once/)).toBeInTheDocument();
  });
});

it("tells Basic which locked pages it can add as its extra, while that extra is on sale", () => {
  const at = (feature: string, data: Billing) => render(
    <MemoryRouter><PlanContext.Provider value={{ billing: data, ready: true, refresh: () => undefined }}><ProLock title="T" description="D" feature={feature} /></PlanContext.Provider></MemoryRouter>,
  );
  for (const feature of ["customer_accounts", "team_roles"]) {
    const { unmount } = at(feature, billing());
    expect(screen.getByText(/add this as your one extra, for ₹249 a month/)).toBeInTheDocument();
    unmount();
  }
  const { unmount } = at("abandoned_cart_list", billing());
  expect(screen.queryByText(/one extra/)).not.toBeInTheDocument();
  unmount();
  at("team_roles", billing({ extras: null }));
  expect(screen.queryByText(/one extra/)).not.toBeInTheDocument();
});

it("warns on every page that a domain is running out", () => {
  const data = billing({ domain_notices: [{ title: "yourshop.in runs out on 1 January 2027", text: "Renew it with the company you bought it from." }], extras: null });
  render(
    <MemoryRouter initialEntries={["/products"]}><PlanContext.Provider value={{ billing: data, ready: true, refresh: () => undefined }}><PlanGate><p>page</p></PlanGate></PlanContext.Provider></MemoryRouter>,
  );
  expect(screen.getByText(/yourshop.in runs out on 1 January 2027/)).toBeInTheDocument();
  expect(screen.getByText("page")).toBeInTheDocument();
});
