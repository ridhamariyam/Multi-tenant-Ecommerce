import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import { AuthProvider } from "../../auth/AuthContext";
import { SuperAdminRoutes } from "../../superadmin/SuperAdminApp";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { clearAllSessions, savePlatformTokens } from "../../utils/storage";

const OPERATOR = { id: "acc-ops", email: "ops@ecommee.example", name: "Ops", phone: null, status: "ACTIVE", is_platform_admin: true, created_at: "2026-11-01T00:00:00Z" };
const OVERVIEW = { brands_total: 1, brands_active: 1, brands_suspended: 0, stores_published: 1, domains_pending: 0, merchant_accounts: 1 };
const STAGES = ["REGISTERED", "SETUP_FEE_PAID", "IN_SETUP", "REVIEW", "FIRST_PAYMENT", "LIVE"].map((key) => ({ key, label: key }));
const CLIENT = {
  tenant_id: "11111111-2222-3333-4444-555555555555", name: "Camaleon Payyans", slug: "camaleon", subdomain: "camaleonpayyans", published: true,
  plan_code: "BASIC", plan_name: "Basic", billing_period: "monthly", subscription_status: "TRIALING", billing_provider: "manual",
  billing_exempt: false, feature_overrides: {}, in_setup: true, paused: false, paused_by_team: false, paused_reason: null,
  next_payment_at: null, razorpay_connected: false, salesperson_id: null, salesperson: null, commission_amount: null, open_notifications: 1,
  setup: { stage: "IN_SETUP", stage_label: "In setup", stages: STAGES, setup_started_at: null, setup_deadline: null, deadline_days_left: null, free_revisions: 1, revisions_used: 0, review_at: null, first_paid_at: null, live_at: null, build_price: null },
  owner_name: "Alzam Ibrahim", owner_email: "owner@camaleon.example", owner_phone: "9446113511", created_at: "2026-12-12T00:00:00Z",
};
const BRAND = {
  brand: { id: CLIENT.tenant_id, name: "Camaleon Payyans", slug: "camaleon", description: null, logo_url: null, contact_email: null, phone: null, currency: "INR", status: "ACTIVE", owner_account_id: "acc-1", created_at: "2026-12-12T00:00:00Z", updated_at: "2026-12-12T00:00:00Z" },
  store: { id: "s-1", name: "Camaleon Payyans", subdomain: "camaleonpayyans", url: "https://camaleonpayyans.ecommee.online", theme: "classic", logo_url: null, favicon_url: null, primary_color: null, secondary_color: null, published: true, published_at: null },
  member_count: 1, suspended_at: null, suspension_reason: null, plan_code: "BASIC", subscription_status: "TRIALING",
};
const meta = { page: 1, page_size: 50, total_items: 1, total_pages: 1 };

afterEach(() => clearAllSessions());

describe("super admin clients", () => {
  it("lists clients as cards and opens one on its own page with contact buttons", async () => {
    mockFetch(
      route("GET", "/platform/auth/me", () => ok(OPERATOR)),
      route("GET", "/platform/auth/two-step", () => ok({ enabled: true, enabled_at: "2026-12-01T00:00:00Z", required: true })),
      route("GET", "/platform/admin/overview", () => ok(OVERVIEW)),
      route("GET", "/platform/admin/notifications", () => ok([])),
      route("GET", "/platform/admin/billing/duplicate-payments", () => ok([])),
      route("GET", `/platform/admin/clients/${CLIENT.tenant_id}/change-requests`, () => ok([])),
      route("GET", `/platform/admin/clients/${CLIENT.tenant_id}`, () => ok(CLIENT)),
      route("GET", "/platform/admin/clients", () => ok([CLIENT])),
      route("GET", "/platform/admin/salespeople", () => ok([])),
      route("GET", "/platform/admin/emails", () => ok([{ id: "e1", tenant_id: CLIENT.tenant_id, client: "Camaleon Payyans", kind: "ready-for-review", subject: "Camaleon Payyans is ready: review it and go live", to_address: "owner@camaleon.example", status: "PENDING", attempts: 0, created_at: "2026-12-20T12:00:00Z", sent_at: null, last_error: null }])),
      route("PUT", `/platform/admin/clients/${CLIENT.tenant_id}/setup`, () => ok({ ...CLIENT, setup: { ...CLIENT.setup, stage: "REVIEW", stage_label: "Review" }, set_password_link: "https://app.ecommee.online/admin/reset-password?token=abc" })),
      route("GET", "/platform/admin/brands", () => ({ body: { success: true, message: "OK", data: [BRAND], meta } })),
    );
    savePlatformTokens("platform-access", "platform-refresh");
    render(<AuthProvider><MemoryRouter initialEntries={["/clients"]}><SuperAdminRoutes /></MemoryRouter></AuthProvider>);

    const card = await screen.findByRole("link", { name: /Camaleon Payyans/ });
    expect(card).toHaveTextContent("Alzam Ibrahim");
    expect(card).toHaveTextContent("1 to do");
    await userEvent.click(card);

    expect(await screen.findByRole("heading", { name: "Camaleon Payyans" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "WhatsApp" })).toHaveAttribute("href", "https://wa.me/919446113511");
    expect(screen.getByRole("link", { name: "Email" })).toHaveAttribute("href", "mailto:owner@camaleon.example");
    expect(within(screen.getByRole("list", { name: "Setup progress" })).getByText("In setup").closest("li")).toHaveClass("current");
    // Moving to Review emails the owner; the sign-in link also shows here, to send on WhatsApp.
    await userEvent.selectOptions(screen.getByLabelText("Stage"), "REVIEW");
    await userEvent.click(screen.getByRole("button", { name: "Save setup" }));
    const invite = await screen.findByRole("region", { name: "Sign-in link" });
    expect(within(invite).getByLabelText("Set-password link")).toHaveValue("https://app.ecommee.online/admin/reset-password?token=abc");
    expect(within(invite).getByRole("link", { name: "Send on WhatsApp" }).getAttribute("href")).toMatch(/^https:\/\/wa\.me\/919446113511\?text=/);
    expect(await screen.findByText(/We emailed owner@camaleon.example/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Emails" }));
    const mails = await screen.findByRole("list", { name: "Emails" });
    expect(within(mails).getByText("Camaleon Payyans is ready: review it and go live")).toBeInTheDocument();
    expect(within(mails).getByText("Waiting to send")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("tab", { name: "Plan & payments" }));
    expect(await screen.findByRole("button", { name: "Record a payment" })).toBeEnabled();
  });

  const base = (client: unknown) => [
    route("GET", "/platform/auth/me", () => ok(OPERATOR)),
    route("GET", "/platform/auth/two-step", () => ok({ enabled: true, enabled_at: "2026-12-01T00:00:00Z", required: true })),
    route("GET", "/platform/admin/overview", () => ok(OVERVIEW)),
    route("GET", `/platform/admin/clients/${CLIENT.tenant_id}`, () => ok(client)),
    route("GET", "/platform/admin/clients", () => ok([client])),
    route("GET", "/platform/admin/brands", () => ({ body: { success: true, message: "OK", data: [BRAND], meta } })),
    (_url: URL, init: RequestInit) => ((init.method ?? "GET") === "GET" ? ok([]) : undefined),
  ] as Parameters<typeof mockFetch>;
  const open = () => {
    savePlatformTokens("platform-access", "platform-refresh");
    render(<AuthProvider><MemoryRouter initialEntries={[`/clients/${CLIENT.tenant_id}`]}><SuperAdminRoutes /></MemoryRouter></AuthProvider>);
  };

  it("warns before making a store live with no first payment, and opens it once confirmed", async () => {
    const bodies: unknown[] = [];
    const reviewing = { ...CLIENT, published: false, preview_url: "https://camaleonpayyans.ecommee.online/?preview=t", setup: { ...CLIENT.setup, stage: "REVIEW" } };
    mockFetch(
      route("POST", `/platform/admin/clients/${CLIENT.tenant_id}/live`, (_url, init) => {
        const body = JSON.parse(String(init.body ?? "{}"));
        bodies.push(body);
        return body.confirm_unpaid ? ok(reviewing) : { status: 409, body: { success: false, message: "No first payment is recorded for Camaleon Payyans. Make it live anyway?", error: { code: "FIRST_PAYMENT_MISSING", message: "No first payment is recorded for Camaleon Payyans. Make it live anyway?", details: [] } } };
      }),
      ...base(reviewing),
    );
    open();
    expect(await screen.findByRole("link", { name: /Preview/ })).toHaveAttribute("href", "https://camaleonpayyans.ecommee.online/?preview=t");
    // One way to go live: the stage list no longer offers it.
    expect(within(screen.getByLabelText("Stage")).queryByRole("option", { name: "Live" })).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Make live" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("No first payment is recorded for Camaleon Payyans");
    expect(bodies).toEqual([{ confirm_unpaid: false }]);
    await userEvent.click(within(dialog).getByRole("button", { name: "Make live without payment" }));
    expect(await screen.findByText(/The store is live/)).toBeInTheDocument();
    expect(bodies).toEqual([{ confirm_unpaid: false }, { confirm_unpaid: true }]);
  });

  it("gives extra days, and sets a store never to pause by itself", async () => {
    const bodies: unknown[] = [];
    const live = { ...CLIENT, in_setup: false, subscription_status: "ACTIVE", billing_provider: "offline", pause_on: "2027-01-30T06:30:00Z", never_auto_pause: false, setup: { ...CLIENT.setup, stage: "LIVE" } };
    mockFetch(
      route("PUT", `/platform/admin/clients/${CLIENT.tenant_id}/late-payment`, (_url, init) => { bodies.push(JSON.parse(String(init.body))); return ok(live); }),
      ...base(live),
    );
    open();
    await userEvent.click(await screen.findByRole("tab", { name: "Plan & payments" }));
    expect(screen.getByText(/pauses by itself on 30 Jan 2027/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Extra days"), "5");
    await userEvent.click(screen.getByRole("button", { name: "Give extra days" }));
    expect(await screen.findByText("Extra days given.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox", { name: /Never pause this store automatically/ }));
    expect(bodies).toEqual([{ extra_days: 5 }, { never_auto_pause: true }]);
  });

  const openClient = (client: object, ...extra: ReturnType<typeof route>[]) => {
    mockFetch(...extra, ...base(client));
    savePlatformTokens("platform-access", "platform-refresh");
    render(<AuthProvider><MemoryRouter initialEntries={[`/clients/${CLIENT.tenant_id}`]}><SuperAdminRoutes /></MemoryRouter></AuthProvider>);
  };

  it("deletes a client for good only after the store's name is typed", async () => {
    let sent: unknown;
    openClient(CLIENT,
      route("GET", `/platform/admin/clients/${CLIENT.tenant_id}/removal`, () => ok({ action: "delete", keeps: [], reason: null })),
      route("POST", `/platform/admin/clients/${CLIENT.tenant_id}/delete`, (init) => { sent = init; return ok({ name: CLIENT.name, logins_removed: 1 }); }),
      route("GET", "/platform/admin/clients", () => ok([])));
    await userEvent.click(await screen.findByRole("button", { name: "Delete client" }));
    const dialog = await screen.findByRole("dialog");
    const go = await within(dialog).findByRole("button", { name: "Delete for good" });
    expect(go).toBeDisabled();
    await userEvent.type(within(dialog).getByRole("textbox"), "Camaleon");
    expect(go).toBeDisabled();
    await userEvent.type(within(dialog).getByRole("textbox"), " payyans");
    await userEvent.click(go);
    expect(await screen.findByText("Camaleon Payyans was deleted.")).toBeInTheDocument();
    expect(sent).toBeDefined();
  });

  it("closes a client who has paid, and says what is kept", async () => {
    openClient(CLIENT,
      route("GET", `/platform/admin/clients/${CLIENT.tenant_id}/removal`, () => ok({ action: "close", keeps: ["payments to Ecommee", "shop orders"], reason: null })),
      route("POST", `/platform/admin/clients/${CLIENT.tenant_id}/close`, () => ok({ ...CLIENT, closed_at: "2026-12-23T00:00:00Z" })));
    await userEvent.click(await screen.findByRole("button", { name: "Delete client" }));
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText(/has payments to Ecommee and shop orders, so those records are kept/)).toBeInTheDocument();
    await userEvent.type(within(dialog).getByRole("textbox"), "Camaleon Payyans");
    await userEvent.click(within(dialog).getByRole("button", { name: "Close client" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
  });

  it("offers to reopen a closed client", async () => {
    openClient({ ...CLIENT, paused: true, closed_at: "2026-12-23T00:00:00Z" });
    expect(await screen.findByRole("button", { name: "Reopen client" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete client" })).not.toBeInTheDocument();
    expect(screen.getByText("Closed")).toBeInTheDocument();
  });

  it("the demo store has no delete button", async () => {
    openClient({ ...CLIENT, billing_exempt: true });
    expect(await screen.findByRole("heading", { name: "Camaleon Payyans" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete client" })).not.toBeInTheDocument();
  });
});
