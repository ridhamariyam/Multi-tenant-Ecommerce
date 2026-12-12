import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AppRoutes } from "../../App";
import { AuthProvider } from "../../auth/AuthContext";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { mockFetch, ok, profile, route } from "../../test/fetchMock";
import { renderApp } from "../../test/renderApp";
import { savePlatformTokens, saveTokens, setBrandId } from "../../utils/storage";

describe("lookbooks", () => {
  it("uploads a cover, pins a product where clicked and saves", async () => {
    const { calls } = mockFetch(
      route("GET", "/auth/me", () => ok(profile({ role: "ADMIN", permissions: ["catalogue.view", "catalogue.manage"] }))),
      route("GET", "/admin/looks", () => ok([])),
      route("GET", "/catalogue/products", () => ok([{ id: "p-1", name: "Reign Tee" }])),
      route("POST", "/catalogue/images/upload", () => ok({ url: "https://media.example/t/cover.png" })),
      route("POST", "/admin/looks", () => ok({ id: "l-1", title: "Monsoon", slug: "monsoon", description: null, cover_url: "https://media.example/t/cover.png", status: "DRAFT", pins: [], published_at: null })),
    );
    renderApp("/lookbooks");

    await userEvent.click(await screen.findByRole("button", { name: "New look" }));
    await userEvent.type(screen.getByLabelText("Title"), "Monsoon");
    await userEvent.upload(screen.getByLabelText(/Cover photo/), new File(["x"], "cover.png", { type: "image/png" }));
    const canvas = (await screen.findByRole("img", { name: "Look cover" })).parentElement!;
    canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 200, height: 400, right: 200, bottom: 400, x: 0, y: 0, toJSON: () => ({}) });
    fireEvent.click(canvas, { clientX: 100, clientY: 100 });
    await userEvent.selectOptions(await screen.findByLabelText("Product for pin 1"), "p-1");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    const created = calls.find((c) => c.init.method === "POST" && c.url.pathname.endsWith("/admin/looks"))!;
    expect(JSON.parse(String(created.init.body))).toEqual({
      title: "Monsoon", cover_url: "https://media.example/t/cover.png", pins: [{ product_id: "p-1", x: 0.5, y: 0.25 }],
    });
  });

  it("on Basic, the Lookbooks page is replaced by the Pro upgrade notice (old looks are kept, not shown)", async () => {
    savePlatformTokens("platform-access", "platform-refresh");
    saveTokens("brand-access", null);
    setBrandId("brand-1");
    const OLD = { id: "l-1", title: "Monsoon", slug: "monsoon", description: null, cover_url: null, status: "DRAFT", pins: [], published_at: null };
    mockFetch(
      route("GET", "/platform/auth/me", () => ok({ id: "acc-1", email: "owner@brand.example", name: "Nora", phone: null, status: "ACTIVE", is_platform_admin: false, created_at: "2026-11-11T00:00:00Z" })),
      route("GET", "/auth/me", () => ok(profile({ role: "ADMIN", permissions: ["catalogue.view", "catalogue.manage"] }))),
      route("GET", "/brand/billing", () => ok({
        plan: null, subscription: null, paused: false, trial_days_left: null,
        effective_plan: { code: "BASIC", name: "Basic", features: { lookbooks: false } },
      })),
      route("GET", "/admin/looks", () => ok([OLD])),
    );
    render(
      <AuthProvider>
        <MemoryRouter initialEntries={["/lookbooks"]}>
          <FlagsProvider fixed={ALL_ON}><AppRoutes /></FlagsProvider>
        </MemoryRouter>
      </AuthProvider>,
    );

    expect(await screen.findByRole("heading", { name: "This is part of Pro" })).toBeInTheDocument();
    expect(screen.queryByText("Monsoon")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New look" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See plans" })).toHaveAttribute("href", "/billing");
  });
});
