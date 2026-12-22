import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../../App";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { AuthProvider } from "../../auth/AuthContext";
import { mockFetch, ok, profile, route } from "../../test/fetchMock";
import { savePlatformTokens, saveTokens, setBrandId } from "../../utils/storage";
import { hostLabel } from "./StoreSection";

const ACCOUNT = { id: "acc-1", email: "owner@northwind.example", name: "Nora", phone: null, status: "ACTIVE", is_platform_admin: false, created_at: "2026-11-11T00:00:00Z" };
const STORE = {
  id: "store-1", name: "Northwind", subdomain: "northwind", url: "https://northwind.ecommee.online", theme: "pulse",
  logo_url: null, favicon_url: null, primary_color: null, secondary_color: null, published: true, published_at: "2026-11-11T00:00:00Z",
};
const DOMAIN = {
  id: "d-1", domain: "shop.northwind.co.in", is_primary: false, verified_at: null, verification_record: "ecomme-verify=abc123",
  created_at: "2026-11-21T10:00:00Z",
  records: [
    { type: "TXT", name: "_ecomme-verify.shop.northwind.co.in", value: "ecomme-verify=abc123", purpose: "Proves you own the domain" },
    { type: "CNAME", name: "shop.northwind.co.in", value: "northwind.ecommee.online", purpose: "Points your domain at your Ecommee store" },
  ],
};
const ADMIN = profile({ role: "ADMIN", permissions: ["dashboard.view", "settings.view", "settings.manage"] });

/** Just what the store screen reads from /brand/billing: the brand's effective features. */
const billingOn = (features: Record<string, boolean>) => ({
  plan: null, subscription: null, paused: false, trial_days_left: null,
  effective_plan: { code: "X", name: "X", features },
});
const BASIC = billingOn({ customer_tags: false, custom_domains: false, theme_templates_all: false });
const GROWTH = billingOn({ customer_tags: true, custom_domains: true, theme_templates_all: true });

const tpl = (key: string, available: boolean, current = false) => ({ key, name: key === "classic" ? "Classic" : "Pulse", description: "", current, available });

function renderStore(check: () => unknown, billing?: unknown, store = STORE, gallery = [tpl("classic", true), tpl("pulse", true)]) {
  savePlatformTokens("platform-access", "platform-refresh");
  saveTokens("brand-access", null);
  setBrandId("brand-1");
  mockFetch(
    route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
    route("GET", "/auth/me", () => ok(ADMIN)),
    route("GET", "/brand/store", () => ok(store)),
    route("GET", "/brand/theme/templates", () => ok(gallery)),
    ...(billing ? [route("GET", "/brand/billing", () => ok(billing))] : []),
    route("GET", "/brand/domains", () => ok([DOMAIN])),
    route("POST", "/brand/domains/d-1/check", () => ok(check())),
    route("GET", /\/api\/v1\/admin\//, () => ok([])),
  );
  render(
    <AuthProvider>
      <MemoryRouter initialEntries={["/store"]}>
        <FlagsProvider fixed={ALL_ON}><AppRoutes /></FlagsProvider>
      </MemoryRouter>
    </AuthProvider>,
  );
}

describe("custom domain setup", () => {
  it("shows the exact records with the Host part registrars ask for, and where to add them", async () => {
    renderStore(() => null);
    const row = (await screen.findByText("shop.northwind.co.in", { selector: "strong" })).closest("li")!;
    const table = within(row).getByRole("table");

    const rows = within(table).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").map((c) => c.textContent));
    expect(rows).toEqual([
      ["TXT", "_ecomme-verify.shop", "ecomme-verify=abc123", "Proves you own the domain"],
      ["CNAME", "shop", "northwind.ecommee.online", "Points your domain at your Ecommee store"],
    ]);
    await userEvent.click(within(row).getByText(/Where do I add these/));
    for (const registrar of ["GoDaddy", "Hostinger", "BigRock"]) expect(within(row).getByText(registrar)).toBeVisible();
    expect(within(row).getByText(/keeps working at your Ecommee address/)).toBeInTheDocument();
  });

  it("checks ownership, pointing and HTTPS in one click and says what is missing", async () => {
    renderStore(() => ({
      domain: { ...DOMAIN, verified_at: "2026-11-21T10:05:00Z" }, verified: true, record_name: "", expected: "", found: [],
      problem: null, routing_ok: true, routing_found: ["northwind.ecommee.online"], routing_problem: null, certificate_ready: false,
      live_url: null, store_url: STORE.url,
    }));
    const row = (await screen.findByText("shop.northwind.co.in", { selector: "strong" })).closest("li")!;

    await userEvent.click(within(row).getByRole("button", { name: "Check now" }));

    const checks = await within(row).findByRole("list", { name: "Checks for shop.northwind.co.in" });
    expect(checks).toHaveTextContent("✓ Ownership (TXT record)");
    expect(checks).toHaveTextContent("✓ Points to your store");
    expect(checks).toHaveTextContent("✗ Secure (HTTPS) certificate — being issued");
    expect(within(checks).queryByRole("link")).not.toBeInTheDocument();
  });

  it("links the live address once everything works", async () => {
    renderStore(() => ({
      domain: { ...DOMAIN, verified_at: "2026-11-21T10:05:00Z" }, verified: true, record_name: "", expected: "", found: [],
      problem: null, routing_ok: true, routing_found: [], routing_problem: null, certificate_ready: true,
      live_url: "https://shop.northwind.co.in", store_url: STORE.url,
    }));
    const row = (await screen.findByText("shop.northwind.co.in", { selector: "strong" })).closest("li")!;

    await userEvent.click(within(row).getByRole("button", { name: "Check now" }));

    expect(await within(row).findByRole("link", { name: "https://shop.northwind.co.in" })).toHaveAttribute("href", "https://shop.northwind.co.in");
  });
});

describe("plan gates on the store screen", () => {
  const options = async () => {
    const select = await screen.findByLabelText("Template");
    return within(select).getAllByRole("option") as HTMLOptionElement[];
  };

  it("Basic: Classic only, and no new domain, but an existing one stays listed", async () => {
    renderStore(() => null, BASIC, { ...STORE, theme: "classic" }, [tpl("classic", true, true), tpl("pulse", false)]);

    await screen.findByText(/own domain isn't included in your plan/);
    await screen.findByRole("option", { name: /Pulse/ });
    const opts = await options();
    expect(opts.filter((o) => !o.disabled).map((o) => o.value)).toEqual(["classic"]);
    expect(opts.find((o) => o.value === "pulse")!.textContent).toMatch(/\(not in your plan\)$/);
    expect(screen.queryByRole("button", { name: "Add domain" })).toBeNull();
    expect(screen.queryByRole("link", { name: "Upgrade" })).toBeNull();
    expect(await screen.findByText("shop.northwind.co.in", { selector: "strong" })).toBeInTheDocument();
  });

  it("after a downgrade the store keeps its template; only switching is locked", async () => {
    renderStore(() => null, BASIC, { ...STORE, theme: "pulse" }, [tpl("classic", true), tpl("pulse", true, true)]);

    await screen.findByText(/keeps its current template/);
    await screen.findByRole("option", { name: /Classic/ });
    expect((await options()).filter((o) => !o.disabled).map((o) => o.value)).toEqual(["classic", "pulse"]);
  });

  it("Growth: every template and the domain form", async () => {
    renderStore(() => null, GROWTH);

    await screen.findByRole("button", { name: "Add domain" });
    expect((await options()).every((o) => !o.disabled)).toBe(true);
    expect(screen.queryByText(/isn't included in your plan/)).toBeNull();
  });
});

describe("hostLabel", () => {
  it("gives the part before the bare domain, '@' for the bare domain itself", () => {
    expect(hostLabel("_ecomme-verify.shop.mybrand.com", "shop.mybrand.com")).toBe("_ecomme-verify.shop");
    expect(hostLabel("mybrand.com", "mybrand.com")).toBe("@");
    expect(hostLabel("_ecomme-verify.mybrand.co.in", "mybrand.co.in")).toBe("_ecomme-verify");
    expect(hostLabel("www.mybrand.co.in", "www.mybrand.co.in")).toBe("www");
  });
});

describe("publish button", () => {
  it("is disabled and says why while the sign-up is waiting for review", async () => {
    const reason = "Your store details are with our team for review. We'll make your store live once they're checked.";
    renderStore(() => ({}), undefined, { ...STORE, published: false, published_at: null, publish_blocked: reason } as unknown as typeof STORE);
    expect(await screen.findByRole("button", { name: "Publish store" })).toBeDisabled();
    expect(screen.getByRole("note")).toHaveTextContent(reason);
  });
});
