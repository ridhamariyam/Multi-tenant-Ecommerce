import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it } from "vitest";
import { AppRoutes } from "../../App";
import { AuthProvider } from "../../auth/AuthContext";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { partnerCode, rememberPartnerCode } from "../referrals/referralCode";

const PARTNER = {
  id: "p1", email: "chitra@example.com", name: "Chitra C", phone: null, city: "Kochi", status: "active", referral_code: "EPABC1234",
  created_at: "2026-12-19T00:00:00Z", approved_at: "2026-12-19T00:00:00Z", has_inviter: true,
};
const SESSION = { access_token: "pa", refresh_token: "pr".repeat(20), token_type: "bearer", partner: PARTNER };
const OVERVIEW = {
  total_earnings: 30000, this_month: 15000, sales_commissions: 15000, referral_rewards: 15000, pending: 15000, available: 15000,
  processing: 0, paid: 0, direct_customers: 1, active_customers: 1, cancelled_customers: 0, direct_partners: 1, invite_slots_left: 2,
  history: Array.from({ length: 12 }, (_, i) => ({ month: `2026-${String(i + 1).padStart(2, "0")}`, amount: i === 11 ? 30000 : 0 })),
};
const LINKS = {
  code: "EPABC1234", active: true, customer_link: "https://app.ecommee.online/admin/register?partner=EPABC1234",
  partner_link: "https://app.ecommee.online/admin/partner/register?invite=EPABC1234", slots_left: 2, website: "https://ecommee.online",
};
const body = (init: RequestInit) => JSON.parse(String(init.body));

function renderAt(path: string, partners = true) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[path]}>
        <FlagsProvider fixed={{ ...ALL_ON, partners }}><AppRoutes /></FlagsProvider>
      </MemoryRouter>
    </AuthProvider>,
  );
}

const signedIn = () => localStorage.setItem("ecommee.partner.session", JSON.stringify({ access: "pa", refresh: "pr" }));

beforeEach(() => localStorage.clear());

describe("partner portal", () => {
  it("is closed while the programme is off", async () => {
    mockFetch();
    renderAt("/partner/register", false);
    expect(await screen.findByText("Not open yet")).toBeInTheDocument();
  });

  it("joins through an invitation, with the terms accepted", async () => {
    const { calls } = mockFetch(
      route("GET", "/partner/codes/EPINV0001", () => ok({ valid: true, code: "EPINV0001", partner: "Biju B." })),
      route("POST", "/partner/auth/register", () => ({ status: 201, ...ok(SESSION) })),
      route("GET", "/partner/me", () => ok(PARTNER)),
      route("GET", "/partner/overview", () => ok(OVERVIEW)),
    );
    renderAt("/partner/register?invite=epinv0001");
    expect(await screen.findByText("Biju B.")).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Full name"), "Chitra C");
    await userEvent.type(screen.getByLabelText("Email"), "chitra@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "long-enough-password");
    await userEvent.click(screen.getByRole("button", { name: "Create partner account" }));
    expect(await screen.findByText(/Read and accept the partner terms/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Create partner account" }));

    expect(await screen.findByRole("heading", { name: "Overview" })).toBeInTheDocument();
    const sent = body(calls.find((c) => c.url.pathname.endsWith("/partner/auth/register"))!.init);
    expect(sent).toMatchObject({ invite_code: "EPINV0001", accept_terms: true, name: "Chitra C" });
    expect(await screen.findByText("₹300")).toBeInTheDocument(); // total earnings
  });

  it("shares links with copy, WhatsApp and a QR code", async () => {
    signedIn();
    mockFetch(route("GET", "/partner/me", () => ok(PARTNER)), route("GET", "/partner/links", () => ok(LINKS)));
    renderAt("/partner/links");
    expect(await screen.findByText(LINKS.customer_link)).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "QR code for your customer link" })).toHaveAttribute("src", expect.stringContaining("data:image/svg+xml"));
    const share = screen.getAllByRole("link", { name: "Share on WhatsApp" })[0];
    expect(share.getAttribute("href")).toContain(encodeURIComponent(LINKS.customer_link));
    expect(screen.getByText(/You can invite 2 more/)).toBeInTheDocument();
  });

  it("lists customers without their contact details", async () => {
    signedIn();
    mockFetch(
      route("GET", "/partner/me", () => ok(PARTNER)),
      route("GET", "/partner/customers", () => ok([{
        business_name: "Kerala Silks", plan: "BASIC", registered_at: "2026-12-19T00:00:00Z", status: "confirmed", subscription_status: "active",
        monthly_commission: 15000, paid_commission_months: 2, months_left: 10, total_earned: 30000,
      }])),
    );
    renderAt("/partner/customers");
    const row = (await screen.findByText("Kerala Silks")).closest("tr")!;
    expect(within(row).getByText("Basic")).toBeInTheDocument();
    expect(within(row).getByText("10")).toBeInTheDocument();
    expect(screen.queryByText(/email|phone/i)).not.toBeInTheDocument();
  });

  it("can't ask for a payout before the payout details are verified", async () => {
    signedIn();
    mockFetch(
      route("GET", "/partner/me", () => ok(PARTNER)),
      route("GET", "/partner/payout-account", () => ok({ method: "upi", holder_name: "Chitra C", masked: "ch***@okbank", verified: false })),
      route("GET", "/partner/payouts", () => ok([])),
      route("GET", "/partner/overview", () => ok(OVERVIEW)),
    );
    renderAt("/partner/payouts");
    expect(await screen.findByText(/ch\*\*\*@okbank/)).toBeInTheDocument();
    expect(screen.getByText("Being checked by our team")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Request payout" })).toBeDisabled();
  });

  it("sends a signed-out partner to log in", async () => {
    mockFetch();
    renderAt("/partner");
    expect(await screen.findByRole("heading", { name: "Partner log in" })).toBeInTheDocument();
  });
});

describe("partner code on store sign-up", () => {
  it("keeps a valid ?partner= code and ignores junk", () => {
    rememberPartnerCode("?partner=ep1234567");
    expect(partnerCode()).toBe("EP1234567");
    rememberPartnerCode("?partner=<script>");
    expect(partnerCode()).toBe("EP1234567");
  });
});
