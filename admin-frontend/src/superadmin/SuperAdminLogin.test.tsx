import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { mockFetch, ok, route } from "../test/fetchMock";
import { SuperAdminRoutes } from "./SuperAdminApp";

const OPERATOR = { id: "acc-ops", email: "ops@platform.example", name: "Ops", phone: null, status: "ACTIVE", is_platform_admin: true, created_at: "2026-11-01T00:00:00Z" };
const OVERVIEW = { brands_total: 0, brands_active: 0, brands_suspended: 0, stores_published: 0, domains_pending: 0, merchant_accounts: 1 };

function renderAt(path: string) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[path]}><SuperAdminRoutes /></MemoryRouter>
    </AuthProvider>,
  );
}

describe("super admin login", () => {
  it("sends a signed-out visitor to the login page", async () => {
    mockFetch();
    renderAt("/");
    expect(await screen.findByRole("heading", { name: "Sign in" })).toBeInTheDocument();
    expect(screen.getByText("SUPER ADMIN")).toBeInTheDocument();
  });

  it("signs an operator in and opens the console", async () => {
    const { calls } = mockFetch(
      route("POST", "/platform/auth/login", () => ok({ access_token: "a", refresh_token: "r", account: OPERATOR })),
      route("GET", "/platform/admin/overview", () => ok(OVERVIEW)),
      route("GET", "/platform/admin/applications/summary", () => ok({ waiting: 0, live_last_7_days: 0, revenue_this_month: 0 })),
      route("GET", "/platform/admin/applications", () => ok([])),
    );
    renderAt("/login");
    await userEvent.type(screen.getByLabelText("Email"), "ops@platform.example");
    await userEvent.type(screen.getByLabelText("Password"), "secret-pass");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Platform" })).toBeInTheDocument();
    const login = calls.find((c) => c.url.pathname.endsWith("/platform/auth/login"))!;
    expect(JSON.parse(String(login.init.body))).toEqual({ email: "ops@platform.example", password: "secret-pass" });
  });

  it("asks for the app code when the account has two-step login on", async () => {
    let tries = 0;
    const { calls } = mockFetch(
      route("POST", "/platform/auth/login", () =>
        ++tries === 1
          ? { status: 401, body: { success: false, message: "Enter the 6-digit code from your authenticator app.", error: { code: "AUTH_TWO_STEP_REQUIRED" } } }
          : ok({ access_token: "a", refresh_token: "r", account: OPERATOR }),
      ),
      route("GET", "/platform/admin/overview", () => ok(OVERVIEW)),
      route("GET", "/platform/admin/applications/summary", () => ok({ waiting: 0, live_last_7_days: 0, revenue_this_month: 0 })),
      route("GET", "/platform/admin/applications", () => ok([])),
    );
    renderAt("/login");
    await userEvent.type(screen.getByLabelText("Email"), "ops@platform.example");
    await userEvent.type(screen.getByLabelText("Password"), "secret-pass");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    const box = await screen.findByLabelText("6-digit code from your authenticator app");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    await userEvent.type(box, "12a3456");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("heading", { name: "Platform" })).toBeInTheDocument();
    const logins = calls.filter((c) => c.url.pathname.endsWith("/platform/auth/login"));
    expect(JSON.parse(String(logins[1].init.body))).toEqual({ email: "ops@platform.example", password: "secret-pass", code: "123456" });
  });
});
