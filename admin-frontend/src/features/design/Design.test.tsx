import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../../App";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { AuthProvider } from "../../auth/AuthContext";
import { mockFetch, ok, profile, route } from "../../test/fetchMock";
import { savePlatformTokens, saveTokens, setBrandId } from "../../utils/storage";
import { designGroups, safeAddress, setAt } from "./fields";

const ACCOUNT = { id: "acc-1", email: "owner@shop.example", name: "Nora", phone: null, status: "ACTIVE", is_platform_admin: false, created_at: "2026-11-11T00:00:00Z" };
const OWNER = profile({ role: "ADMIN", permissions: ["dashboard.view", "cms.view", "cms.manage", "catalogue.view"] });
const STORE = {
  id: "store-1", name: "Camaleon", subdomain: "camaleonpayyans", url: "https://camaleonpayyans.ecommee.online", theme: "classic",
  logo_url: null, favicon_url: null, primary_color: null, secondary_color: null, published: true, published_at: null,
};
const TEMPLATE = {
  name: "Camaleon",
  header: { region: "IN", searchPlaceholder: "Search", promo: [{ text: "Delivery across Kerala", link: "/policies/shipping-returns" }], nav: [{ label: "New In", href: "/products?sort=newest" }] },
  home: [
    { kind: "hero_image", picture: [{ src: "/_next/static/media/hero.jpg", mobile: null, alt: "Hero" }], href: "/products", cta: "Shop now" },
    { kind: "products", title: "Launches", products: [], fromStore: 16, link: "/products?sort=newest" },
  ],
  footer: { columns: [], pitchLead: "Style", pitchStrong: "for every generation", copy: "", privacyLabel: "Privacy", emailPlaceholder: "", rating: null, socials: [], copyright: "© Camaleon", region: "IN", payments: [] },
};
const EMPTY = { draft: null, published: null, draft_updated_at: null, published_at: null };
const body = (init: RequestInit) => JSON.parse(String(init.body));

function renderDesign(design: unknown = EMPTY) {
  savePlatformTokens("platform-access", "platform-refresh");
  saveTokens("brand-access", null);
  setBrandId("brand-1");
  const mock = mockFetch(
    route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
    route("GET", "/auth/me", () => ok(OWNER)),
    route("GET", "/brand/store", () => ok(STORE)),
    route("GET", "/brand/design", () => ok(design)),
    route("POST", "/brand/design/preview", () => ok({ token: "preview-token", expires_at: "2026-12-15T20:00:00Z" })),
    route("PUT", "/brand/design/draft", (_u, init) => ok({ ...EMPTY, draft: body(init).content, draft_updated_at: "2026-12-15T18:00:00Z" })),
    route("POST", "/brand/design/publish", () => ok({ ...EMPTY, published: TEMPLATE, published_at: "2026-12-15T18:01:00Z" })),
    (url) => (url.pathname === "/design-template" ? { body: { template: TEMPLATE } } : undefined),
    route("GET", /\/api\/v1\/(admin|brand|catalogue)\//, () => ok([])),
  );
  render(
    <AuthProvider>
      <MemoryRouter initialEntries={["/design"]}>
        <FlagsProvider fixed={ALL_ON}><AppRoutes /></FlagsProvider>
      </MemoryRouter>
    </AuthProvider>,
  );
  return mock;
}

describe("Store design", () => {
  it("starts from the store's own design and previews the draft beside the editor", async () => {
    renderDesign();
    expect(await screen.findByRole("heading", { name: "Store design" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /1\. Hero banner/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /2\. Product row: Launches/ })).toBeInTheDocument();
    const frame = await screen.findByTitle("Store preview");
    expect(frame.getAttribute("src")).toBe("https://camaleonpayyans.ecommee.online/?design_preview=preview-token");
    expect(screen.getByRole("status", { name: "" })).toHaveTextContent("Original design");
  });

  it("saves edited words and a hidden block as a draft, then publishes", async () => {
    const { calls } = renderDesign();
    await userEvent.click(await screen.findByRole("button", { name: /Top bar messages/ }));
    const message = screen.getByLabelText("Message 1 · Text");
    await userEvent.clear(message);
    await userEvent.type(message, "Free delivery this week");
    const launches = screen.getByRole("button", { name: /Product row: Launches/ }).closest(".design-group") as HTMLElement;
    await userEvent.click(within(launches).getByLabelText("Show on store"));

    await userEvent.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(calls.some((c) => c.init.method === "PUT")).toBe(true));
    const saved = body(calls.find((c) => c.init.method === "PUT")!.init).content;
    expect(saved.header.promo[0].text).toBe("Free delivery this week");
    expect(saved.home[1].hidden).toBe(true);
    expect(saved.home[0].picture[0].src).toBe("/_next/static/media/hero.jpg"); // untouched values kept

    await userEvent.click(screen.getByRole("button", { name: "Publish" }));
    await waitFor(() => expect(calls.some((c) => c.url.pathname.endsWith("/brand/design/publish"))).toBe(true));
  });

  it("won't save a link that isn't a /path or https://", async () => {
    renderDesign();
    await userEvent.click(await screen.findByRole("button", { name: /Menu/ }));
    const link = screen.getByLabelText("Menu item 1 · Link");
    await userEvent.clear(link);
    await userEvent.type(link, "javascript:alert(1)");
    expect(screen.getByRole("alert")).toHaveTextContent("use a link starting with / or https://");
    expect(screen.getByRole("button", { name: "Save draft" })).toBeDisabled();
  });
});

describe("design fields", () => {
  it("offers words, pictures and links but never structure", () => {
    const groups = designGroups(TEMPLATE);
    const paths = groups.flatMap((g) => g.fields.map((f) => f.path.join(".")));
    expect(paths).toContain("home.0.picture.0.src");
    expect(paths).toContain("home.0.cta");
    expect(paths).not.toContain("home.0.kind");
    expect(paths).not.toContain("home.1.fromStore");
    expect(groups.find((g) => g.id === "home-1")?.hidePath).toEqual(["home", 1, "hidden"]);
  });

  it("changes one value without touching the original", () => {
    const changed = setAt(TEMPLATE, ["home", 0, "cta"], "Explore");
    expect((changed.home[0] as { cta: string }).cta).toBe("Explore");
    expect(TEMPLATE.home[0].cta).toBe("Shop now");
  });

  it("knows a safe address", () => {
    expect(["/products", "https://wa.me/91", "mailto:a@b.c", "tel:+91", ""].every(safeAddress)).toBe(true);
    expect(["javascript:x", "//evil.example", "http://x.example"].some(safeAddress)).toBe(false);
  });
});
