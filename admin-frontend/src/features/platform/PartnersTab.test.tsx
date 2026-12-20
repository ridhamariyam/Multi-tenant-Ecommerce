import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { SuperAdminRoutes } from "../../superadmin/SuperAdminApp";
import { AuthProvider } from "../../auth/AuthContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { savePlatformTokens } from "../../utils/storage";

const OPERATOR = { id: "acc-ops", email: "ops@platform.example", name: "Ops", phone: null, status: "ACTIVE", is_platform_admin: true, created_at: "2026-11-01T00:00:00Z" };
const OVERVIEW = { brands_total: 1, brands_active: 1, brands_suspended: 0, stores_published: 1, domains_pending: 0, merchant_accounts: 1 };
const SUMMARY = { enabled: false, partners: 1, pending_partners: 1, active_partners: 0, customers: 0, ledger: {}, open_alerts: 0, open_payouts: 0 };
const PENDING = {
  id: "p1", name: "Anu A", email: "anu@example.com", phone: null, city: null, status: "pending", referral_code: "EPANU0001", parent: null,
  invite_slot: null, created_at: "2026-12-19T00:00:00Z", approved_at: null, status_reason: null, customers: 0, earned: 0, payout_account: null,
};

describe("super admin partners tab", () => {
  it("says the programme is off and approves a pending partner", async () => {
    let status = "pending";
    const { calls } = mockFetch(
      route("GET", "/platform/auth/me", () => ok(OPERATOR)),
      route("GET", "/platform/admin/overview", () => ok(OVERVIEW)),
      route("GET", "/platform/admin/clients", () => ok([])),
      route("GET", /\/platform\/admin\/clients/, () => ok([])),
      route("GET", "/platform/partners/summary", () => ok(SUMMARY)),
      route("GET", "/platform/partners", () => ok([{ ...PENDING, status }])),
      route("POST", "/platform/partners/p1/status", () => { status = "active"; return ok({ id: "p1", status }); }),
      (url) => (url.pathname.startsWith("/api/v1/platform/admin/") ? ok([]) : undefined),
    );
    savePlatformTokens("platform-access", "platform-refresh");
    render(<AuthProvider><MemoryRouter initialEntries={["/"]}><SuperAdminRoutes /></MemoryRouter></AuthProvider>);

    await userEvent.click(await screen.findByRole("link", { name: "Partners" }));
    expect(await screen.findByText(/The programme is/)).toBeInTheDocument();
    const row = (await screen.findByText("Anu A")).closest("tr")!;
    await userEvent.click(within(row).getByRole("button", { name: "Approve" }));

    expect(await screen.findByText("Anu A: done")).toBeInTheDocument();
    const sent = calls.find((c) => c.url.pathname.endsWith("/platform/partners/p1/status"))!;
    expect(JSON.parse(String(sent.init.body))).toMatchObject({ action: "approve" });
  });
});
