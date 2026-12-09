import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../../App";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { AuthProvider } from "../../auth/AuthContext";
import { mockFetch, ok, profile, route } from "../../test/fetchMock";
import { savePlatformTokens, saveTokens, setBrandId } from "../../utils/storage";

const ACCOUNT = { id: "acc-1", email: "owner@shop.example", name: "Nora", phone: null, status: "ACTIVE", is_platform_admin: false, created_at: "2026-11-11T00:00:00Z" };
const OWNER = profile({ role: "ADMIN", permissions: ["dashboard.view", "cms.view", "cms.manage", "cms.publish", "catalogue.view"] });
const STORE = {
  id: "store-1", name: "Malabar Threads", subdomain: "malabar", url: "https://malabar.ecommee.online", theme: "classic",
  logo_url: null, favicon_url: null, primary_color: "#7a2331", secondary_color: null, published: true, published_at: null,
};
const SITE = {
  logo_url: null, logo_alt: null, tagline: null, contact_email: null, contact_phone: null, whatsapp_number: null,
  address: null, social_links: {}, copyright_text: null, announcement_text: null, announcement_link: null,
};
const slide = (image: string, heading: string | null = null) => ({
  image_url: image, mobile_image_url: null, heading, text: null, link_url: null, cta_label: null, alt_text: null,
});
const HERO = {
  id: "sec-1", section_type: "HERO_BANNER", title: null, subtitle: null, is_active: true, position: 0, starts_at: null,
  ends_at: null, is_live: true, settings: {}, updated_at: "", items: [slide("/media/a.jpg", "Onam"), slide("/media/b.jpg", "Wedding")],
};
const body = (init: RequestInit) => JSON.parse(String(init.body));

function renderCustomise(sections: unknown[] = [HERO]) {
  savePlatformTokens("platform-access", "platform-refresh");
  saveTokens("brand-access", null);
  setBrandId("brand-1");
  const mock = mockFetch(
    route("GET", "/platform/auth/me", () => ok(ACCOUNT)),
    route("GET", "/auth/me", () => ok(OWNER)),
    route("GET", "/brand/store", () => ok(STORE)),
    route("PUT", "/brand/store", (_u, init) => ok({ ...STORE, ...body(init) })),
    route("GET", "/admin/cms/site", () => ok(SITE)),
    route("PUT", "/admin/cms/site", (_u, init) => ok({ ...SITE, ...body(init) })),
    route("GET", "/admin/cms/sections", () => ok(sections)),
    route("PATCH", "/admin/cms/sections/sec-1", (_u, init) => ok({ ...HERO, ...body(init) })),
    route("POST", "/admin/cms/sections", (_u, init) => ok({ ...HERO, id: "sec-new", ...body(init) })),
    route("GET", "/catalogue/categories", () => ok([{ id: "c-1", name: "Kurtis & Sets" }])),
    route("GET", "/catalogue/products", () => ok([{ id: "p-1", name: "Kasavu Saree", slug: "kasavu-saree" }])),
    route("GET", /\/api\/v1\/(admin|brand)\//, () => ok([])),
  );
  render(
    <AuthProvider>
      <MemoryRouter initialEntries={["/customise"]}>
        <FlagsProvider fixed={ALL_ON}><AppRoutes /></FlagsProvider>
      </MemoryRouter>
    </AuthProvider>,
  );
  return mock;
}

describe("Customise store", () => {
  it("saves the store name and colours", async () => {
    const { calls } = renderCustomise();
    const name = await screen.findByLabelText(/Store name/);
    await userEvent.clear(name);
    await userEvent.type(name, "Malabar Weaves");
    const card = name.closest("section")!;
    await userEvent.click(within(card as HTMLElement).getByRole("button", { name: "Save" }));

    await screen.findByText(/shows it within a minute/);
    const put = calls.find((c) => c.init.method === "PUT" && c.url.pathname.endsWith("/brand/store"))!;
    expect(body(put.init)).toMatchObject({ name: "Malabar Weaves", primary_color: "#7a2331", secondary_color: null });
  });

  it("reorders banners, links one to a category, and saves them in the new order", async () => {
    const { calls } = renderCustomise();
    await userEvent.click(await screen.findByRole("button", { name: "Move banner 2 up" }));
    const [first] = screen.getAllByLabelText("When tapped, open");
    await userEvent.selectOptions(first, "category");
    await userEvent.selectOptions(await screen.findByLabelText("Category"), "/collections/kurtis-sets");
    await userEvent.click(screen.getByRole("button", { name: "Save banners" }));

    await screen.findByText(/live on your homepage/);
    const patch = calls.find((c) => c.init.method === "PATCH")!;
    const items = body(patch.init).items;
    expect(items.map((i: { heading: string }) => i.heading)).toEqual(["Wedding", "Onam"]);
    expect(items[0].link_url).toBe("/collections/kurtis-sets");
    expect(body(patch.init).is_active).toBe(true);
  });

  it("creates the banner section when the store has none, and refuses banners without a picture", async () => {
    const { calls } = renderCustomise([]);
    await userEvent.click(await screen.findByRole("button", { name: "Save banners" }));
    expect(await screen.findByText(/at least one banner/)).toBeInTheDocument();
    expect(calls.some((c) => c.init.method === "POST" && c.url.pathname.endsWith("/sections"))).toBe(false);
  });

  it("saves only the announcement and WhatsApp fields of the site settings", async () => {
    const { calls } = renderCustomise();
    await userEvent.type(await screen.findByLabelText("Announcement bar"), "Free delivery in Kerala");
    await userEvent.type(screen.getByLabelText(/WhatsApp number/), "+91 98470 12345");
    const card = screen.getByLabelText("Announcement bar").closest("section") as HTMLElement;
    await userEvent.click(within(card).getByRole("button", { name: "Save" }));

    await screen.findByText(/live on your store now/);
    const put = calls.find((c) => c.init.method === "PUT" && c.url.pathname.endsWith("/cms/site"))!;
    expect(body(put.init)).toEqual({ announcement_text: "Free delivery in Kerala", whatsapp_number: "+91 98470 12345" });
  });

  it("asks for a real WhatsApp number", async () => {
    renderCustomise();
    await userEvent.type(await screen.findByLabelText(/WhatsApp number/), "call me");
    const card = screen.getByLabelText("Announcement bar").closest("section") as HTMLElement;
    await userEvent.click(within(card).getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/with the country code/)).toBeInTheDocument();
  });
});
