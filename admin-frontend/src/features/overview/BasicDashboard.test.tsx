import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { mockFetch, ok, route } from "../../test/fetchMock";
import BasicDashboard, { lastSevenDays } from "./BasicDashboard";

const auth = vi.hoisted(() => ({ can: vi.fn(() => true), merchant: { name: "Alzam Ibrahim" }, user: { name: "Admin" } }));
vi.mock("../../auth/AuthContext", () => ({ useAuth: () => auth }));

const days = lastSevenDays();
const overview = {
  orders: { today: 2, pending: 3, processing: 4, shipped: 1, delivered: 6, cancelled: 0 },
  products: { total: 42 },
  inventory: { low_stock_count: 1, out_of_stock_count: 5, low_stock_variants: [], out_of_stock_variants: [] },
  insights: {
    attention: { new_orders: 3, awaiting_packing: 4, awaiting_shipment: 1, in_transit: 0, advance_pending: 0 },
    comparison: { today_revenue: "2398.00", yesterday_revenue: "1199.00", revenue_vs_yesterday_pct: 100 },
  },
};

function setup(gateway: { connected: boolean }, salesRows?: unknown[]) {
  return mockFetch(
    route("GET", "/admin/dashboard", () => ok(overview)),
    route("GET", "/admin/payment-gateway", () => ok({ source: gateway.connected ? "own" : "none", connected: gateway.connected, is_enabled: gateway.connected, key_id: null, mode: null, has_webhook_secret: false, verified_at: null, webhook_url: "" })),
    route("GET", "/admin/reports/sales", () => ok({ currency: "INR", summary: { orders: 5, revenue: "3597.00", average_order_value: "719.40" }, rows: salesRows ?? [{ period: days[6], orders: 2, revenue: "2398.00", average_order_value: "1199" }, { period: days[5], orders: 1, revenue: "1199.00", average_order_value: "1199" }] })),
    route("GET", "/admin/reports/sales-by-product", () => ok([{ product_id: "p1", product_name: "Denim jeans", units_sold: 3, net_sales: "2997.00" }, { product_id: "p2", product_name: "Kids T-shirt", units_sold: 2, net_sales: "600.00" }])),
  );
}
const show = () => render(<MemoryRouter><BasicDashboard /></MemoryRouter>);

beforeEach(() => auth.can.mockReturnValue(true));

describe("Basic dashboard", () => {
  it("greets the owner and shows four plain-language numbers", async () => {
    setup({ connected: true });
    show();
    expect(screen.getByRole("heading", { name: "Hello, Alzam" })).toBeInTheDocument();
    const tiles = await screen.findByRole("list", { name: "Today at a glance" });
    expect(within(tiles).getByText("Today's sales").closest("li")).toHaveTextContent("₹2,398");
    expect(within(tiles).getByText("Orders to pack").closest("li")).toHaveTextContent("7");
    expect(within(tiles).getByText("Products").closest("li")).toHaveTextContent("42");
    expect(within(tiles).getByText("Sizes sold out").closest("li")).toHaveTextContent("5");
  });

  it("asks to connect Razorpay until it is connected", async () => {
    setup({ connected: false });
    show();
    const card = await screen.findByRole("region", { name: "Accept UPI and card payments" });
    expect(within(card).getByRole("link", { name: "Connect Razorpay" })).toHaveAttribute("href", "/online-payments");
  });

  it("hides the Razorpay card once it is connected", async () => {
    setup({ connected: true });
    show();
    await screen.findByRole("list", { name: "Today at a glance" });
    await screen.findByText("Denim jeans");
    expect(screen.queryByRole("region", { name: "Accept UPI and card payments" })).not.toBeInTheDocument();
  });

  it("charts sales for each of the last 7 days, zero days included", async () => {
    setup({ connected: true });
    show();
    const chart = await screen.findByRole("img", { name: /Sales, last 7 days/ });
    expect(chart.querySelectorAll("[data-day]")).toHaveLength(7);
    expect(screen.getByRole("table", { name: "Sales, last 7 days" })).toHaveTextContent("₹2,398");
  });

  it("shows orders by status with counts beside each colour", async () => {
    setup({ connected: true });
    show();
    const legend = await screen.findByRole("list", { name: "Orders by status" });
    expect(within(legend).getByText("New").closest("li")).toHaveTextContent("3");
    expect(within(legend).getByText("Packing").closest("li")).toHaveTextContent("4");
    expect(within(legend).getByText("Delivered").closest("li")).toHaveTextContent("6");
  });

  it("lists the best sellers with their sales", async () => {
    setup({ connected: true });
    show();
    const best = await screen.findByRole("list", { name: "Best sellers, last 7 days" });
    expect(within(best).getAllByRole("listitem")[0]).toHaveTextContent("Denim jeans");
    expect(within(best).getAllByRole("listitem")[0]).toHaveTextContent("₹2,997");
  });

  it("says so plainly when there were no sales", async () => {
    setup({ connected: true }, []);
    show();
    const section = await screen.findByRole("region", { name: "Sales, last 7 days" });
    expect(await within(section).findByText("No sales yet in the last 7 days. They'll show here day by day.")).toBeInTheDocument();
  });
});
