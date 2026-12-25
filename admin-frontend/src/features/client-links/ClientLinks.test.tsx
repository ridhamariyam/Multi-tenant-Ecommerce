import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../../App";
import { adminLinks } from "../../api/clientLinks";
import { AuthProvider } from "../../auth/AuthContext";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import SuperAdminApp from "../../superadmin/SuperAdminApp";
import { clearAllSessions, savePlatformTokens } from "../../utils/storage";
import { payOrder } from "../billing/razorpayCheckout";
import ClientLinks from "./ClientLinks";
import ClientLinksTab from "./ClientLinksTab";

vi.mock("../billing/razorpayCheckout", () => ({ payOrder: vi.fn(), authorizeSubscription: vi.fn() }));

const A = "/platform/admin/client-links";
const R = "/platform/admin/custom-requests";
const QUOTE = {
  plan_code: "BASIC", plan_name: "Basic", billing_period: "monthly", level: "default", own_domain: false, tax: 0, due_before_live: 0, total: 119900, then: 69900, currency: "INR",
  lines: [{ label: "One-time setup", amount: 50000 }, { label: "First month of Basic", amount: 69900 }],
};
const LINK = {
  id: "l1", client_name: "Asha", shop_name: "Asha Silks", whatsapp: "919847012345", email: null, status: "not_sent", state: "active",
  url: "https://app.ecommee.online/admin/join/tok", whatsapp_url: "https://wa.me/919847012345?text=Hi%20Asha", found_by: "me", found_by_name: null,
  commission: null, created_at: "2026-12-23T00:00:00Z", expires_at: "2026-12-30T06:30:00Z", renewal_asked_at: null, quote: QUOTE,
};
const PEOPLE = [
  { kind: "salesperson", id: "s1", name: "Archa", active: true, can_create_links: false },
  { kind: "partner", id: "p1", name: "Biju", active: false, can_create_links: false },
];
const LEVELS = { levels: [{ key: "default", name: "Default", description: "", amount: 0 }, { key: "classic", name: "Classic", description: "", amount: 50000 }] };
const body = (init: RequestInit) => JSON.parse(String(init.body));

const renderAt = (path: string, flags = {}) => render(
  <AuthProvider><MemoryRouter initialEntries={[path]}>
    <FlagsProvider fixed={{ ...ALL_ON, partners: true, client_links: true, ...flags }}><AppRoutes /></FlagsProvider>
  </MemoryRouter></AuthProvider>,
);

beforeEach(() => { clearAllSessions(); localStorage.clear(); });

describe("creating a client link", () => {
  it("shows the server's total and never sends a price", async () => {
    const { calls } = mockFetch(
      route("GET", A, () => ok([])), route("GET", R, () => ok([])), route("GET", `${A}/options`, () => ok(LEVELS)),
      route("POST", `${A}/quote`, (_, init) => ok(body(init).level === "classic" ? { ...QUOTE, total: 169900 } : QUOTE)),
      route("POST", A, () => ({ status: 201, ...ok(LINK) })),
    );
    render(<ClientLinks api={adminLinks} people={PEOPLE as never} />);
    await userEvent.click(screen.getByRole("button", { name: "+ New client" }));
    expect(await screen.findByText("₹1,199")).toBeInTheDocument();
    await userEvent.click(await screen.findByLabelText(/Classic/));
    expect(await screen.findByText("₹1,699")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Client's name"), "Asha");
    await userEvent.type(screen.getByLabelText("Shop name"), "Asha Silks");
    await userEvent.type(screen.getByLabelText("WhatsApp number"), "9847012345");
    expect(screen.queryByRole("option", { name: /Biju/ })).not.toBeInTheDocument(); // not active
    await userEvent.selectOptions(screen.getByLabelText("Who found this client?"), "salesperson:s1");
    await userEvent.click(screen.getByRole("button", { name: "Make the link" }));
    await waitFor(() => expect(screen.queryByRole("form", { name: "New client" })).not.toBeInTheDocument());
    const sent = body(calls.find((c) => c.url.pathname.endsWith("/client-links") && c.init.method === "POST")!.init);
    expect(sent).toEqual({
      client_name: "Asha", shop_name: "Asha Silks", whatsapp: "9847012345", email: null, plan_code: "BASIC", billing_period: "monthly",
      level: "classic", own_domain: false, found_by: "salesperson", person_id: "s1",
    });
  });

  it("offers the plan's extras, one only on Basic, and clears them when the plan changes", async () => {
    const X = (key: string, name: string, most = 1) => ({ key, name, description: "", most });
    const { calls } = mockFetch(
      route("GET", A, () => ok([])), route("GET", R, () => ok([])),
      route("GET", `${A}/options`, () => ok({ ...LEVELS, extra_price: { monthly: 24900, yearly: 249900 }, extras: { BASIC: [X("customer_accounts", "Customer accounts"), X("staff_login", "Extra staff login")], PRO: [X("staff_login", "Extra staff login", 20)] } })),
      route("POST", `${A}/quote`, () => ok(QUOTE)),
    );
    render(<ClientLinks api={adminLinks} people={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "+ New client" }));
    await userEvent.click(await screen.findByLabelText(/Customer accounts/));
    await userEvent.click(screen.getByLabelText(/Extra staff login/));
    expect(screen.getByLabelText(/Customer accounts/)).not.toBeChecked();
    const last = () => body(calls.filter((c) => c.url.pathname.endsWith("/quote")).at(-1)!.init).extras;
    await waitFor(() => expect(last()).toEqual({ staff_login: 1 }));
    await userEvent.selectOptions(screen.getByLabelText("Plan"), "PRO");
    await waitFor(() => expect(last()).toEqual({}));
    expect(screen.getByLabelText("How many: Extra staff login")).toHaveValue(0);
  });

  it("lists what the chosen plan includes, and asks for a price for Custom", async () => {
    const included = { BASIC: ["Up to 100 products", "Coupons"], PRO: ["Up to 1,000 products", "Coupons", "Your own domain"], CUSTOM: ["Anything we have to build"] };
    const size = { key: "small", name: "Small", starts_from: false, build: 399900, plan_monthly: 29900, plan_yearly: 329900, software_monthly: 59900, software_yearly: 659900 };
    const { calls } = mockFetch(
      route("GET", A, () => ok([])), route("GET", R, () => ok([])), route("GET", `${A}/options`, () => ok({ ...LEVELS, included, custom_sizes: [size] })),
      route("POST", `${A}/quote`, () => ok(QUOTE)), route("POST", R, () => ({ status: 201, ...ok({}) })),
    );
    render(<ClientLinks api={adminLinks} people={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "+ New client" }));
    await userEvent.type(screen.getByLabelText("Client's name"), "Asha");
    const items = (name: string) => within(screen.getByRole("list", { name })).getAllByRole("listitem").map((x) => x.textContent);
    await screen.findByRole("list", { name: "Included in Basic" });
    expect(items("Included in Basic")).toEqual(included.BASIC);
    await userEvent.selectOptions(screen.getByLabelText("Plan"), "PRO");
    expect(items("Only in Pro")).toEqual(["Up to 1,000 products", "Your own domain"]);
    expect(items("Same as Basic")).toEqual(["Coupons"]);

    const quotes = () => calls.filter((c) => c.url.pathname.endsWith("/quote")).length;
    const before = quotes();
    await userEvent.selectOptions(screen.getByLabelText("Plan"), "CUSTOM");
    expect(items("Included in Custom")).toEqual(included.CUSTOM);
    expect(screen.getByText(/₹3,999/)).toBeInTheDocument();
    expect(screen.queryByText("Template (paid once)")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Make the link" })).not.toBeInTheDocument();
    expect(quotes()).toBe(before); // Custom has no total until the team sets one
    expect(screen.getByLabelText("Client")).toHaveValue("Asha");
    await userEvent.type(screen.getByLabelText("What do they need?"), "A booking page");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(screen.queryByLabelText("Plan")).not.toBeInTheDocument());
    const asked = calls.find((c) => c.url.pathname.endsWith("/custom-requests") && c.init.method === "POST");
    expect(body(asked!.init)).toMatchObject({ client_name: "Asha", need: "A booking page" });
    await waitFor(() => expect(calls.filter((c) => c.url.pathname.endsWith("/custom-requests") && c.init.method !== "POST")).toHaveLength(2)); // the new request shows
  });

  it("warns about a client who already has a store, then lets me go on", async () => {
    const warning = "This phone number already has a store: Old Store.";
    const { calls } = mockFetch(
      route("GET", A, () => ok([])), route("GET", R, () => ok([])), route("GET", `${A}/options`, () => ok(LEVELS)), route("POST", `${A}/quote`, () => ok(QUOTE)),
      route("POST", A, (_, init) => body(init).confirm_duplicate
        ? { status: 201, ...ok(LINK) }
        : { status: 409, body: { success: false, message: warning, error: { code: "CONFLICT", details: [{ reason: "duplicate_client", message: warning }] } } }),
    );
    render(<ClientLinks api={adminLinks} />);
    await userEvent.click(screen.getByRole("button", { name: "+ New client" }));
    await screen.findByText("₹1,199");
    await userEvent.type(screen.getByLabelText("Client's name"), "Asha");
    await userEvent.type(screen.getByLabelText("Shop name"), "Asha Silks");
    await userEvent.type(screen.getByLabelText("WhatsApp number"), "9847012345");
    await userEvent.click(screen.getByRole("button", { name: "Make the link" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(warning);
    await userEvent.click(screen.getByRole("button", { name: "Make the link anyway" }));
    await waitFor(() => expect(screen.queryByRole("form", { name: "New client" })).not.toBeInTheDocument());
    expect(calls.filter((c) => c.init.method === "POST" && c.url.pathname.endsWith("/client-links"))).toHaveLength(2);
  });
});

describe("the list", () => {
  it("opens WhatsApp for me to press send, and marks the link sent", async () => {
    let status = "not_sent";
    mockFetch(
      route("GET", A, () => ok([{ ...LINK, status }])), route("GET", R, () => ok([])),
      route("POST", `${A}/l1/sent`, () => { status = "sent"; return ok({ ...LINK, status }); }),
    );
    render(<ClientLinks api={adminLinks} />);
    const send = await screen.findByRole("link", { name: "Send on WhatsApp" });
    expect(send).toHaveAttribute("href", LINK.whatsapp_url);
    expect(screen.queryByText("(done)", { exact: false })).not.toBeInTheDocument();
    await userEvent.click(send);
    const steps = screen.getByRole("list", { name: "Progress" });
    await waitFor(() => expect(within(steps).getAllByRole("listitem").filter((s) => s.className === "done")).toHaveLength(1));
  });

  it("shows an expired link, that the client asked, and who found them", async () => {
    mockFetch(route("GET", A, () => ok([{
      ...LINK, status: "opened", state: "expired", whatsapp_url: null, renewal_asked_at: "2026-12-31T00:00:00Z",
      found_by: "salesperson", found_by_name: "Archa", commission: "Commission to be decided",
    }])), route("GET", R, () => ok([])));
    render(<ClientLinks api={adminLinks} />);
    expect(await screen.findByText(/asked for a new one/)).toBeInTheDocument();
    expect(screen.getByText("Commission to be decided")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Renew for 7 days" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Send on WhatsApp" })).not.toBeInTheDocument();
  });
});

it("Super admin changes a price and switches Archa on", async () => {
  const saved: unknown[] = [];
  let on = false;
  mockFetch(
    route("GET", A, () => ok([])), route("GET", R, () => ok([])),
    route("GET", `${A}/prices`, () => ok([{ key: "level:premium", name: "Premium design", amount: 70000 }])),
    route("PUT", `${A}/prices/level:premium`, (_, init) => { saved.push(body(init)); return ok({ key: "level:premium", name: "Premium design", amount: 90000 }); }),
    route("GET", `${A}/people`, () => ok([{ ...PEOPLE[0], can_create_links: on }])),
    route("PUT", `${A}/people/salesperson/s1`, (_, init) => { on = body(init).can_create_links; return ok({ ...PEOPLE[0], can_create_links: on }); }),
  );
  render(<ClientLinksTab />);
  const form = await screen.findByRole("form", { name: "Premium design" });
  await userEvent.clear(within(form).getByLabelText("Price (₹)"));
  await userEvent.type(within(form).getByLabelText("Price (₹)"), "900");
  await userEvent.click(within(form).getByRole("button", { name: "Save" }));
  expect(await within(form).findByText("Saved.")).toBeInTheDocument();
  expect(saved).toEqual([{ amount: 90000 }]);
  await userEvent.click(screen.getByRole("checkbox", { name: /Archa/ }));
  await waitFor(() => expect(screen.getByRole("checkbox", { name: /Archa/ })).toBeChecked());
});

describe("Custom requests", () => {
  const ASKED = {
    id: "r1", client_name: "Asha", need: "Booking page", problem: null, example_url: null, budget: null, deadline: null, state: "asked", asked_by: "Archa", question: null, answer: null,
    setup_price: null, upfront_price: null, monthly_price: null, yearly_price: null, days: null, included: null, not_included: null, valid_until: null, created_at: "2026-12-23T00:00:00Z",
  };
  const QUOTED = { ...ASKED, state: "quoted", setup_price: 999900, upfront_price: 500000, monthly_price: 59900, days: 20, included: "Booking page", not_included: "Photos", valid_until: "2027-01-07T00:00:00Z" };

  it("the team sets a price, and a link is made from it", async () => {
    let row: object = ASKED;
    const { calls } = mockFetch(
      route("GET", A, () => ok([])), route("GET", R, () => ok([row])), route("GET", `${A}/options`, () => ok(LEVELS)),
      route("PUT", `${R}/r1/quote`, () => { row = QUOTED; return ok(row); }),
      route("POST", `${A}/quote`, () => ok({ ...QUOTE, plan_code: "CUSTOM", total: 559900, due_before_live: 499900 })),
    );
    render(<ClientLinks api={adminLinks} team />);
    await userEvent.click(await screen.findByRole("button", { name: "Set the price" }));
    const form = screen.getByRole("form", { name: "Price for Asha" });
    for (const [label, value] of [["Build price (₹)", "9999"], ["Paid upfront (₹)", "5000"], ["Each month (₹)", "599"], ["Ready in (days)", "20"], ["What's included (one per line)", "Booking page"], ["What's not included", "Photos"]]) {
      await userEvent.type(within(form).getByLabelText(label), value);
    }
    await userEvent.click(within(form).getByRole("button", { name: "Save the price" }));
    await userEvent.click(await screen.findByRole("button", { name: "Make the client link" }));
    expect(body(calls.find((c) => c.init.method === "PUT")!.init)).toEqual({
      setup_price: 999900, upfront_price: 500000, monthly_price: 59900, yearly_price: null, days: 20, included: "Booking page", not_included: "Photos",
    });
    expect(await screen.findByText("₹4,999", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByLabelText("Client's name")).toHaveValue("Asha");
    expect(screen.queryByLabelText("Plan")).not.toBeInTheDocument();
    expect(body(calls.find((c) => c.url.pathname.endsWith("/client-links/quote"))!.init)).toMatchObject({ plan_code: "CUSTOM", custom_request_id: "r1" });
  });

  it("a partner answers a question but has no price buttons", async () => {
    const { calls } = mockFetch(
      route("GET", A, () => ok([])), route("GET", R, () => ok([{ ...ASKED, state: "question", question: "How many slots?" }])), route("POST", `${R}/r1/answer`, () => ok(ASKED)),
    );
    render(<ClientLinks api={adminLinks} />);
    await userEvent.click(await screen.findByRole("button", { name: "Answer" }));
    expect(screen.queryByRole("button", { name: /price$/ })).toHaveTextContent("Ask for a price");
    await userEvent.type(screen.getByLabelText("Your answer"), "Twenty");
    await userEvent.click(screen.getByRole("button", { name: "Send" }));
    await waitFor(() => expect(calls.some((c) => c.url.pathname.endsWith("/r1/answer") && body(c.init).text === "Twenty")).toBe(true));
  });
});

describe("the partner portal", () => {
  const partner = (can: boolean) => ({
    id: "p1", email: "a@example.com", name: "Archa", phone: null, city: null, status: "active", referral_code: "EPABC", created_at: "2026-12-19T00:00:00Z",
    approved_at: null, has_inviter: false, can_create_links: can,
  });
  it.each([[true, true], [false, false]])("offers it only when switched on (%s)", async (can, shown) => {
    localStorage.setItem("ecommee.partner.session", JSON.stringify({ access: "pa", refresh: "pr" }));
    mockFetch(route("GET", "/partner/me", () => ok(partner(can))), route("GET", "/partner/client-links", () => ok([])), route("GET", "/partner/custom-requests", () => ok([])), route("GET", "/partner/profile", () => ok({})));
    renderAt("/partner/profile");
    await screen.findByText("Code EPABC");
    expect(screen.queryAllByRole("link", { name: "Create a client" })).toHaveLength(shown ? 1 : 0);
  });
});

describe("the client's page", () => {
  const VIEW = {
    state: "active", shop_name: "Asha Silks", asked: false, client_name: "Asha", expires_at: LINK.expires_at, quote: QUOTE, email: null, answers: {}, missing: ["You: enter your email"],
    levels: LEVELS.levels, included: ["100 products"], not_included: null, build_days: 7, policies: { terms: "t1", privacy: "p1", refund: "r1" },
    refund_terms: ["The setup fee is not refundable."], domain_note: "You buy the domain in your own name.", sign_in_email: null,
  };
  const READY = { ...VIEW, email: "asha@silks.example", missing: [] };
  const ORDER = { order_id: "order_1", key_id: "k", amount: 119900, currency: "INR", label: "Asha Silks: Basic" };

  it("saves the first step and moves on", async () => {
    const { calls } = mockFetch(route("POST", "/client-links/open", () => ok(VIEW)), route("POST", "/client-links/save", () => ok({ ...VIEW, email: "asha@silks.example", missing: ["Look: x"] })));
    renderAt("/join/tok");
    expect(await screen.findByRole("heading", { name: "Hello Asha" })).toBeInTheDocument();
    expect(calls[0].url.href).not.toContain("tok"); // the private token isn't in the API address
    await userEvent.type(screen.getByLabelText(/^Email/), "asha@silks.example");
    await userEvent.click(screen.getByRole("button", { name: /next|save|continue/i }));
    expect(await screen.findByText(/Step 2 of 6/)).toBeInTheDocument();
    expect(body(calls.find((c) => c.url.pathname.endsWith("/save"))!.init)).toMatchObject({ token: "tok", email: "asha@silks.example" });
  });

  it("changing the design shows the server's new total", async () => {
    mockFetch(
      route("POST", "/client-links/open", () => ok(READY)),
      route("POST", "/client-links/save", (_, init) => ok({ ...READY, quote: { ...QUOTE, level: body(init).level, total: 169900 } })),
    );
    renderAt("/join/tok");
    await userEvent.click(await screen.findByRole("button", { name: /back/i }));
    await userEvent.click(screen.getByLabelText(/Classic/));
    expect(await screen.findByText("₹1,699")).toBeInTheDocument();
  });

  it("asks for the policies, pays, and waits for the server before saying registered", async () => {
    let paid = false;
    const { calls } = mockFetch(
      route("POST", "/client-links/open", () => ok(paid ? { ...READY, state: "paid", quote: null, sign_in_email: "as***@silks.example" } : READY)),
      route("POST", "/client-links/pay", () => ok(ORDER)),
    );
    vi.mocked(payOrder).mockResolvedValueOnce({ kind: "paid", razorpay_order_id: "order_1", razorpay_payment_id: "pay_1", razorpay_signature: "s" });
    renderAt("/join/tok");
    await userEvent.click(await screen.findByRole("button", { name: "Pay ₹1,199" }));
    expect(await screen.findByText("Please tick this first.")).toBeInTheDocument();
    expect(payOrder).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Pay ₹1,199" }));
    expect(await screen.findByRole("heading", { name: "Confirming your payment…" })).toBeInTheDocument();
    expect(body(calls.find((c) => c.url.pathname.endsWith("/pay"))!.init)).toEqual({ token: "tok", policies: READY.policies });
    paid = true;
    expect(await screen.findByRole("heading", { name: "Asha Silks is registered" }, { timeout: 6000 })).toBeInTheDocument();
    expect(screen.getByText("as***@silks.example")).toBeInTheDocument();
  }, 10_000);

  it("a closed payment window charges nobody and lets them try again", async () => {
    mockFetch(route("POST", "/client-links/open", () => ok(READY)), route("POST", "/client-links/pay", () => ok(ORDER)));
    vi.mocked(payOrder).mockResolvedValueOnce({ kind: "dismissed" });
    renderAt("/join/tok");
    await userEvent.click(await screen.findByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Pay ₹1,199" }));
    expect(await screen.findByText(/Payment window closed/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Pay ₹1,199" })).toBeEnabled();
  });

  it("explains an expired link and asks for a new one", async () => {
    mockFetch(
      route("POST", "/client-links/open", () => ok({ ...VIEW, state: "expired", client_name: null, quote: null })),
      route("POST", "/client-links/ask-new", () => ok({ ...VIEW, state: "expired", asked: true })),
    );
    renderAt("/join/tok");
    expect(await screen.findByRole("heading", { name: "This link has expired" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Ask for a new link" }));
    expect(await screen.findByRole("status")).toHaveTextContent("We've told the Ecommee team");
  });
  it("says so when the link is wrong", async () => {
    mockFetch(route("POST", "/client-links/open", () => ({ status: 404, body: { success: false, message: "This link isn't valid.", error: { code: "NOT_FOUND" } } })));
    renderAt("/join/nope");
    expect(await screen.findByText("This link isn't valid.")).toBeInTheDocument();
  });
});

describe("Super admin menu", () => {
  const OPERATOR = { id: "acc-ops", email: "ops@ecommee.example", name: "Ops", phone: null, status: "ACTIVE", is_platform_admin: true, created_at: "2026-11-01T00:00:00Z" };
  it.each([[true, 1], [false, 0]])("follows the switch from the server (%s)", async (on, items) => {
    window.history.pushState({}, "", "/superadmin/client-links");
    savePlatformTokens("platform-access", "platform-refresh");
    mockFetch(
      route("GET", "/platform/flags", () => ok({ client_links: on })),
      route("GET", "/platform/auth/me", () => ok(OPERATOR)),
      route("GET", "/platform/auth/two-step", () => ok({ enabled: true, enabled_at: null, required: true })),
      route("GET", /./, () => ok([])),
    );
    render(<SuperAdminApp />);
    await screen.findByRole("navigation", { name: "Super admin sections" });
    if (on) expect(await screen.findByRole("heading", { name: "Client links" })).toBeInTheDocument();
    else await waitFor(() => expect(window.location.pathname).not.toContain("client-links"));
    expect(screen.queryAllByRole("link", { name: "Client links" })).toHaveLength(items);
  });
});
