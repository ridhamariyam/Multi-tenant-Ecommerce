import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it } from "vitest";
import { SuperAdminRoutes } from "../../superadmin/SuperAdminApp";
import { AuthProvider } from "../../auth/AuthContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { clearAllSessions, savePlatformTokens } from "../../utils/storage";

const OPERATOR = { id: "acc-ops", email: "ops@platform.example", name: "Ops", phone: null, status: "ACTIVE", is_platform_admin: true, created_at: "2026-11-01T00:00:00Z" };
const OVERVIEW = { brands_total: 1, brands_active: 1, brands_suspended: 0, stores_published: 1, domains_pending: 0, merchant_accounts: 1 };
const ROW = {
  brand_id: "b-1", brand_name: "Camaleon Payyans", subdomain: "camaleonpayyans", owner_name: "Alzam Ibrahim", owner_email: "alzam@x.example",
  owner_phone: "+918281326707", status: "SUBMITTED", plan_code: "BASIC", billing_period: "monthly", paid: false, submitted_at: "2026-12-12T09:00:00Z", live_at: null,
};
const DETAIL = {
  ...ROW, review_note: null, set_up_at: null, missing: [],
  answers: {
    shop: { town: "Konni", instagram: "https://www.instagram.com/payyans_konni" },
    look: { logo_url: "https://cdn.example.com/logo.png", color: "#5F259F", tagline: "Style for every generation", about: "Since 2013." },
    catalogue: { categories: ["Shirts", "Jeans"], products: [{ name: "Denim jeans", price: 1199, photo_url: "https://cdn.example.com/p1.jpg", category: "Jeans" }] },
    delivery: { area: "All of Kerala", charge: 100, days: "5 days", cod: false, returns: "No returns or exchanges", address: "YMCA Building, Konni", support_whatsapp: "+919446113511", razorpay_ready: true },
  },
};

function show(...more: Parameters<typeof mockFetch>) {
  savePlatformTokens("platform-access", "platform-refresh");
  const mocked = mockFetch(
    ...more,
    route("GET", "/platform/auth/me", () => ok(OPERATOR)),
    route("GET", "/platform/admin/overview", () => ok(OVERVIEW)),
    route("GET", "/platform/admin/applications/summary", () => ok({ waiting: 1, live_last_7_days: 2, revenue_this_month: 119900 })),
    route("GET", "/platform/admin/applications/b-1", () => ok(DETAIL)),
    route("GET", "/platform/admin/applications", () => ok([ROW])),
    (_url, init) => ((init.method ?? "GET") === "GET" ? ok([]) : undefined),
  );
  render(
    <AuthProvider>
      <MemoryRouter initialEntries={["/"]}>
        <SuperAdminRoutes />
      </MemoryRouter>
    </AuthProvider>,
  );
  return mocked;
}

/** The console opens on Clients; the sign-ups are one tab along. */
async function showApplications(...more: Parameters<typeof mockFetch>) {
  const mocked = show(...more);
  await userEvent.click(await screen.findByRole("tab", { name: "Applications" }));
  return mocked;
}

afterEach(() => clearAllSessions());

describe("Applications (sign-ups) in the Platform console", () => {
  it("is a tab after Clients, with the numbers and the sign-ups waiting", async () => {
    show();
    expect(await screen.findByRole("tab", { name: "Clients", selected: true })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: "Applications" }));
    expect(await screen.findByRole("tab", { name: "Applications", selected: true })).toBeInTheDocument();
    const numbers = await screen.findByRole("list", { name: "Sign-ups at a glance" });
    await waitFor(() => expect(within(numbers).getByText("Waiting for review").closest("li")).toHaveTextContent("1"));
    expect(within(numbers).getByText("Live in the last 7 days").closest("li")).toHaveTextContent("2");
    expect(within(numbers).getByText("Received this month").closest("li")).toHaveTextContent("₹1,199");
    const row = (await screen.findByText("Camaleon Payyans")).closest("tr")!;
    expect(row).toHaveTextContent("Alzam Ibrahim");
    expect(row).toHaveTextContent("Waiting for review");
    expect(row).toHaveTextContent("Not paid");
  });

  it("shows every answer with the logo and product photos", async () => {
    await showApplications();
    await userEvent.click(await screen.findByRole("button", { name: "Open Camaleon Payyans" }));
    const detail = await screen.findByRole("region", { name: "Camaleon Payyans sign-up" });
    expect(within(detail).getByRole("img", { name: "Camaleon Payyans logo" })).toHaveAttribute("src", "https://cdn.example.com/logo.png");
    expect(within(detail).getByRole("img", { name: "Denim jeans" })).toBeInTheDocument();
    expect(detail).toHaveTextContent("₹1,199");
    expect(detail).toHaveTextContent("No returns or exchanges");
    expect(detail).toHaveTextContent("Cash on delivery: No");
  });

  it("sets up the store, then makes it live", async () => {
    const mocked = await showApplications(
      route("POST", "/platform/admin/applications/b-1/setup", () => ok({ ...DETAIL, set_up_at: "2026-12-12T10:00:00Z" })),
      route("POST", "/platform/admin/applications/b-1/live", () => ok({ ...DETAIL, status: "LIVE", live_at: "2026-12-12T11:00:00Z" })),
    );
    await userEvent.click(await screen.findByRole("button", { name: "Open Camaleon Payyans" }));
    const detail = await screen.findByRole("region", { name: "Camaleon Payyans sign-up" });
    await userEvent.click(within(detail).getByRole("button", { name: "Set up store" }));
    expect(await within(detail).findByText(/Store set up from the answers/)).toBeInTheDocument();
    await userEvent.click(within(detail).getByRole("button", { name: "Make live" }));
    await waitFor(() => expect(mocked.calls.some((c) => c.url.pathname.endsWith("/b-1/live"))).toBe(true));
  });

  it("asks the client for changes with a note", async () => {
    const mocked = await showApplications(route("POST", "/platform/admin/applications/b-1/changes", () => ok({ ...DETAIL, status: "CHANGES_REQUESTED", review_note: "Clearer logo please." })));
    await userEvent.click(await screen.findByRole("button", { name: "Open Camaleon Payyans" }));
    const detail = await screen.findByRole("region", { name: "Camaleon Payyans sign-up" });
    await userEvent.type(within(detail).getByLabelText("What should they change?"), "Clearer logo please.");
    await userEvent.click(within(detail).getByRole("button", { name: "Ask for changes" }));
    await waitFor(() => {
      const call = mocked.calls.find((c) => c.url.pathname.endsWith("/b-1/changes"));
      expect(JSON.parse(String(call?.init.body))).toEqual({ note: "Clearer logo please." });
    });
  });
});
