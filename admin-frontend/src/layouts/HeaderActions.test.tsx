import { screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { mockFetch, ok, profile, route } from "../test/fetchMock";
import { renderApp } from "../test/renderApp";

function setup() {
  mockFetch(
    route("GET", "/auth/me", () => ok(profile({ role: "ADMIN", permissions: ["orders.view", "catalogue.view", "catalogue.manage", "coupons.manage", "cms.view", "reports.view"] }))),
    route("GET", "/admin/orders", () => ok([], { page: 1, page_size: 20, total_items: 0, total_pages: 0 })),
  );
  renderApp("/orders");
}

describe("Header", () => {
  it("is one simple row: menu, page name and notifications; no quick actions, refresh or sign out", async () => {
    setup();
    await screen.findByRole("heading", { name: "Orders" });
    const header = screen.getByRole("banner");
    expect(within(header).getByRole("button", { name: "Toggle menu" })).toBeInTheDocument();
    expect(within(header).getByText("Orders")).toBeInTheDocument();
    expect(within(header).getByRole("button", { name: "Notifications" })).toBeInTheDocument();
    expect(within(header).queryByRole("button", { name: "Quick Actions" })).not.toBeInTheDocument();
    expect(within(header).queryByRole("button", { name: "Refresh workspace data" })).not.toBeInTheDocument();
    expect(within(header).queryByRole("button", { name: "Sign out" })).not.toBeInTheDocument();
    expect(within(header).queryByText("Workspace")).not.toBeInTheDocument();
  });
});
