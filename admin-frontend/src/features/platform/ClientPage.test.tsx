import { render, screen, within } from "@testing-library/react";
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
});
