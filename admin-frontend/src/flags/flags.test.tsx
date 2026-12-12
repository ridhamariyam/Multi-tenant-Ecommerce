import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../App";
import { AuthProvider } from "../auth/AuthContext";
import { mockFetch, ok, profile, route } from "../test/fetchMock";
import { savePlatformTokens, saveTokens, setBrandId } from "../utils/storage";
import { FlagsProvider } from "./FlagsContext";

// Requirement 2026-12-08: Shiprocket and the AI studio are parked behind
// platform flags that default to off; the console hides them while off.
const ACCOUNT = {
  id: "acc-1", email: "owner@northwind.example", name: "Nora Owner", phone: null,
  status: "ACTIVE", is_platform_admin: false, created_at: "2026-11-11T00:00:00Z",
};
const ADMIN = profile({ role: "ADMIN", permissions: ["dashboard.view", "catalogue.view", "settings.view", "settings.manage"] });

function signInBrand() {
  saveTokens("brand-access", null);
  setBrandId("brand-1");
  savePlatformTokens("platform-access", "platform-refresh");
}

function renderWithServerFlags(path: string) {
  return render(
    <FlagsProvider>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </FlagsProvider>,
  );
}

const baseRoutes = (flags: { shiprocket: boolean; ai_studio: boolean }) => [
  route("GET", "/platform/flags", () => ok(flags)),
  route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
  route("GET", "/auth/me", () => ok(ADMIN)),
  route("GET", "/brand/billing", () => ({ status: 403, body: { success: false, message: "no", error_code: "PERMISSION_DENIED" } })),
  route("GET", /\/api\/v1\/(admin|brand)\//, () => ok([])),
];

describe("parked features", () => {
  it("hides the AI studio and sends its screen home while the flag is off", async () => {
    signInBrand();
    mockFetch(...baseRoutes({ shiprocket: false, ai_studio: false }));
    renderWithServerFlags("/ai-studio");

    const nav = await screen.findByRole("navigation", { name: "Admin sections" });
    expect(await within(nav).findByRole("link", { name: "Products" })).toBeInTheDocument();
    expect(within(nav).queryByRole("link", { name: "AI studio" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: /AI studio/i })).not.toBeInTheDocument();
  });

  it("shows the AI studio once the operator turns the flag on", async () => {
    signInBrand();
    mockFetch(...baseRoutes({ shiprocket: false, ai_studio: true }));
    renderWithServerFlags("/products");

    const nav = await screen.findByRole("navigation", { name: "Admin sections" });
    expect(await within(nav).findByRole("link", { name: "AI studio" })).toHaveAttribute("href", "/ai-studio");
  });
});
