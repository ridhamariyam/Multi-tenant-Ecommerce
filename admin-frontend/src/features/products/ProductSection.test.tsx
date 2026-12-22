import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { mockFetch, ok, profile, route } from "../../test/fetchMock";
import { renderApp } from "../../test/renderApp";
import ProductImage from "./ProductImage";

const product = (id: string, overrides: Record<string, unknown> = {}) => ({
  id, category_id: "c1", name: `Product ${id}`, slug: `product-${id}`, short_description: null,
  description: null, brand: null, status: "ACTIVE", gender: "WOMEN", fabric: null,
  occasion: null, sleeve: null, neckline: null, fabric_details: null, washing_instructions: null,
  country_of_origin: null, size_chart: null, hsn_code: null, gst_rate: null, is_featured: false,
  seo_title: null, seo_description: null, options: [], images: [], ...overrides,
});
const paged = (rows: unknown[], current = 1, total = rows.length) => ok(rows, {
  page: current, page_size: 100, total_items: total, total_pages: Math.ceil(total / 100),
});
const me = route("GET", "/auth/me", () => ok(profile({ role: "ADMIN", permissions: ["catalogue.view", "catalogue.manage"] })));
const categories = route("GET", "/catalogue/categories", () => ok([]));

const noVariants = (id: string) => [
  route("GET", `/catalogue/products/${id}/variants`, () => paged([])),
  route("GET", `/catalogue/products/${id}/images`, () => ok([])),
];
const variant = (id: string, size: string, quantity: number, overrides: Record<string, unknown> = {}) => ({
  id, product_id: "p1", sku: `KURTA-${size}`, name: size, price: "499.00", status: "ACTIVE", sale_price: null, sale_starts_at: null,
  sale_ends_at: null, effective_price: "499.00", is_on_sale: false, options: { Size: size },
  inventory: { variant_id: id, available_quantity: quantity, reserved_quantity: 0, low_stock_threshold: 5, sellable_quantity: quantity, is_low_stock: false },
  ...overrides,
});
const bodies = (calls: ReturnType<typeof mockFetch>["calls"], method: string, path: string) =>
  calls.filter((call) => call.init.method === method && call.url.pathname.endsWith(path)).map((call) => JSON.parse((call.init.body as string) ?? "null"));

describe("Products listing", () => {
  it("creates a reusable fabric from a new product, selects it, and reloads it for editing", async () => {
    localStorage.clear(); sessionStorage.clear();
    const values: Array<{ id: string; attribute: "fabric"; value: string; is_active: boolean; position: number; product_count: number }> = [];
    const { calls } = mockFetch(me,
      route("GET", "/catalogue/categories", () => ok([], { page: 1, page_size: 100, total_items: 0, total_pages: 1 })),
      route("GET", "/catalogue/attributes", () => ok(values)),
      route("POST", "/catalogue/attributes", (_url, init) => {
        const body = JSON.parse(init.body as string);
        const created = { id: "fabric-1", attribute: body.attribute, value: body.value, is_active: true, position: 0, product_count: 0 } as const;
        values.push(created);
        return ok(created);
      }),
      route("GET", "/catalogue/products/p1", () => ok(product("p1"))), ...noVariants("p1"),
    );
    const app = renderApp("/products/new");
    await screen.findByRole("combobox", { name: "fabric" });
    await userEvent.type(screen.getByRole("textbox", { name: "Name" }), "Unfinished kurta");
    await userEvent.click(screen.getByRole("button", { name: "+ Add new occasion" }));
    await userEvent.type(screen.getByRole("textbox", { name: "New occasion name" }), "Festival");
    await userEvent.click(within(screen.getByRole("textbox", { name: "New occasion name" }).closest(".attribute-picker")!).getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Unfinished kurta");
    await userEvent.click(screen.getByRole("button", { name: "+ Add new fabric" }));
    await userEvent.type(screen.getByRole("textbox", { name: "New fabric name" }), "  Handloom  ");
    await userEvent.click(within(screen.getByRole("textbox", { name: "New fabric name" }).closest(".attribute-picker") as HTMLElement).getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByRole("combobox", { name: "fabric" })).toHaveValue("Handloom"));
    expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue("Unfinished kurta");
    expect(calls.filter((call) => call.url.pathname.endsWith("/catalogue/attributes") && call.init.method === "POST")).toHaveLength(1);
    expect(calls.some((call) => call.url.pathname.endsWith("/catalogue/products") && call.init.method === "POST")).toBe(false);
    app.unmount();
    const editor = renderApp("/products/p1");
    const fabric = await screen.findByRole("combobox", { name: "fabric" });
    await waitFor(() => expect(within(fabric).getByRole("option", { name: "Handloom" })).toBeInTheDocument());
    editor.unmount();
    renderApp("/categories");
    await userEvent.click(await screen.findByRole("tab", { name: "Filter values" }));
    expect(await screen.findByText("Handloom")).toBeInTheDocument();
    localStorage.clear(); sessionStorage.clear();
  });
  it("shows each missing field in plain words, then creates a draft with a variant per size", async () => {
    localStorage.clear();
    const created = product("p1", { name: "Cotton Kurta", slug: "cotton-kurta", status: "DRAFT" });
    let status = "DRAFT";
    const saved: ReturnType<typeof variant>[] = [];
    const { calls } = mockFetch(me,
      route("GET", "/catalogue/categories", () => ok([{ id: "c1", name: "Kurtas", parent_id: null, status: "ACTIVE" }])),
      route("GET", "/catalogue/attributes", () => ok([])),
      route("POST", "/catalogue/images/upload", () => ok({ url: "/media/kurta.jpg" })),
      route("POST", "/catalogue/products", () => ok(created)),
      route("GET", "/catalogue/products/p1", () => ok({ ...created, status })),
      route("PATCH", "/catalogue/products/p1", (_url, init) => { status = JSON.parse(init.body as string).status; return ok(created); }),
      route("POST", "/catalogue/products/p1/variants", (_url, init) => {
        const body = JSON.parse(init.body as string);
        saved.push(variant(`v${saved.length}`, body.options[0].value, body.initial_quantity, { sku: body.sku }));
        return ok(saved[saved.length - 1]);
      }),
      route("GET", "/catalogue/products/p1/variants", () => paged(saved)),
      route("GET", "/catalogue/products/p1/images", () => ok([])),
    );
    renderApp("/products/new");
    const name = await screen.findByRole("textbox", { name: "Name" });
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(name).toHaveAccessibleDescription("Enter the product name.");
    expect(screen.getByRole("combobox", { name: "Category" })).toHaveAccessibleDescription("Choose a category.");
    expect(screen.getByRole("textbox", { name: "Price (₹)" })).toHaveAccessibleDescription("Enter the price.");
    expect(screen.getByRole("textbox", { name: "Size, row 1" })).toHaveAccessibleDescription("Enter the size.");
    expect(calls.some((call) => call.init.method === "POST")).toBe(false);
    await userEvent.type(name, "Cotton Kurta");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "c1");
    await userEvent.upload(screen.getByLabelText("Choose product photos"), new File(["png"], "kurta.png", { type: "image/png" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Price (₹)" }), "499");

    // Size, quantity, Enter, next size...
    await userEvent.type(screen.getByRole("textbox", { name: "Size, row 1" }), "22{Enter}");
    expect(screen.getByRole("textbox", { name: "Quantity for size 22" })).toHaveFocus();
    await userEvent.keyboard("3{Enter}");
    expect(screen.getByRole("textbox", { name: "Size, row 2" })).toHaveFocus();
    await userEvent.keyboard("22");
    expect(screen.getByRole("textbox", { name: "Size, row 2" })).toHaveAccessibleDescription(/already added size 22/);
    await userEvent.keyboard("{Backspace}4");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(screen.getByRole("textbox", { name: "Quantity for size 24" })).toHaveAccessibleDescription("Enter how many you have. 0 means out of stock.");
    await userEvent.type(screen.getByRole("textbox", { name: "Quantity for size 24" }), "0");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));

    expect(await screen.findByText("Saved as a draft.")).toBeInTheDocument();
    expect(bodies(calls, "POST", "/catalogue/products")[0]).toMatchObject({ status: "DRAFT", brand: null, size_chart: null, images: [{ url: "/media/kurta.jpg", is_primary: true }] });
    expect(bodies(calls, "POST", "/p1/variants")).toEqual([
      expect.objectContaining({ sku: "COTTON-KURTA-22", price: "499.00", status: "ACTIVE", initial_quantity: 3, options: [{ name: "Size", value: "22" }] }),
      expect.objectContaining({ sku: "COTTON-KURTA-24", initial_quantity: 0 }),
    ]);
    expect(await screen.findByRole("textbox", { name: "Quantity for size 22" })).toHaveValue("3");
    await userEvent.click(within(screen.getByText("Saved as a draft.").closest(".status") as HTMLElement).getByRole("button", { name: "Show in my shop" }));
    expect(await screen.findByText("This product is now in your shop")).toBeInTheDocument();
    expect(bodies(calls, "PATCH", "/products/p1")).toEqual([{ status: "ACTIVE" }]);
  });

  it("splits pasted sizes into rows and saves a product without sizes with one quantity", async () => {
    localStorage.clear();
    const created = product("p1", { slug: "scarf", status: "DRAFT" });
    const { calls } = mockFetch(me,
      route("GET", "/catalogue/categories", () => ok([{ id: "c1", name: "Kurtas", parent_id: null, status: "ACTIVE" }])),
      route("GET", "/catalogue/attributes", () => ok([])),
      route("POST", "/catalogue/images/upload", () => ok({ url: "/media/kurta.jpg" })),
      route("POST", "/catalogue/products", () => ok(created)),
      route("GET", "/catalogue/products/p1", () => ok(created)),
      route("POST", "/catalogue/products/p1/variants", () => ok(variant("v1", "", 7, { options: {} }))),
      ...noVariants("p1"),
    );
    renderApp("/products/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Name" }), "Scarf");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "c1");
    await userEvent.upload(screen.getByLabelText("Choose product photos"), new File(["png"], "kurta.png", { type: "image/png" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Price (₹)" }), "499");
    await userEvent.click(screen.getByRole("textbox", { name: "Size, row 1" }));
    await userEvent.paste("22,24,26");
    expect(screen.getByRole("textbox", { name: "Quantity for size 22" })).toHaveFocus();
    expect(screen.getByRole("textbox", { name: "Quantity for size 26" })).toHaveValue("");
    // The size chart starts with those sizes.
    await userEvent.click(screen.getByRole("checkbox", { name: "This product has a size chart" }));
    expect(screen.getAllByRole("textbox", { name: "Size" }).map((box) => (box as HTMLInputElement).value)).toEqual(["22", "24", "26"]);
    await userEvent.click(screen.getByRole("checkbox", { name: "This product has a size chart" }));

    await userEvent.click(screen.getByRole("checkbox", { name: "This product has no sizes" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Quantity" }), "7");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Saved as a draft.");
    expect(bodies(calls, "POST", "/p1/variants")).toEqual([expect.objectContaining({ sku: "SCARF", name: "Standard", options: [], initial_quantity: 7 })]);
  });

  it("keeps the typed sizes when only they fail, and never creates the product twice", async () => {
    localStorage.clear();
    const created = product("p1", { slug: "kurta", status: "DRAFT" });
    let online = false;
    const saved: ReturnType<typeof variant>[] = [];
    const { calls } = mockFetch(me,
      route("GET", "/catalogue/categories", () => ok([{ id: "c1", name: "Kurtas", parent_id: null, status: "ACTIVE" }])),
      route("GET", "/catalogue/attributes", () => ok([])),
      route("POST", "/catalogue/images/upload", () => ok({ url: "/media/kurta.jpg" })),
      route("POST", "/catalogue/products", () => ok(created)),
      route("GET", "/catalogue/products/p1", () => ok(created)),
      route("PATCH", "/catalogue/products/p1", () => ok(created)),
      route("POST", "/catalogue/products/p1/variants", (_url, init) => {
        const body = JSON.parse(init.body as string);
        if (saved.length === 1 && !online) return { status: 503, body: { message: "Connection lost" } };
        saved.push(variant(`v${saved.length}`, body.options[0].value, body.initial_quantity, { sku: body.sku }));
        return ok(saved[saved.length - 1]);
      }),
      route("GET", "/catalogue/products/p1/variants", () => paged(saved)),
      route("GET", "/catalogue/products/p1/images", () => ok([])),
    );
    renderApp("/products/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Name" }), "Kurta");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "c1");
    await userEvent.upload(screen.getByLabelText("Choose product photos"), new File(["png"], "kurta.png", { type: "image/png" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Price (₹)" }), "499");
    await userEvent.type(screen.getByRole("textbox", { name: "Size, row 1" }), "22{Enter}3{Enter}24{Enter}5");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/not all of its sizes were/)).toBeInTheDocument();
    expect(await screen.findByRole("textbox", { name: "Quantity for size 24" })).toHaveValue("5");
    online = true;
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("Saved.");
    expect(saved.map((row) => row.sku)).toEqual(["KURTA-22", "KURTA-24"]);
    expect(bodies(calls, "POST", "/catalogue/products")).toHaveLength(1);
    expect(localStorage.getItem("cliq-admin-product-sizes:p1")).toBeNull();
  });

  it("edits sizes: sends only the difference in stock, keeps SKUs, archives a removed size", async () => {
    const existing = product("p1", { options: [{ id: "o1", name: "Size", position: 0 }] });
    let rows = [variant("v22", "22", 3), variant("v24", "24", 5), variant("v26", "26", 2)];
    const { calls } = mockFetch(me, categories,
      route("GET", "/catalogue/attributes", () => ok([])),
      route("GET", "/catalogue/products/p1", () => ok(existing)),
      route("PATCH", "/catalogue/products/p1", () => ok(existing)),
      route("GET", "/catalogue/products/p1/variants", () => paged(rows)),
      route("GET", "/catalogue/products/p1/images", () => ok([])),
      route("POST", "/catalogue/products/p1/variants", () => { rows = [...rows, variant("v28", "28", 9)]; return ok(rows[rows.length - 1]); }),
      route("POST", "/catalogue/variants/v22/inventory/adjust", () => { rows[0] = variant("v22", "22", 9); return ok(null); }),
      route("DELETE", "/catalogue/variants/v26", () => { rows = rows.map((row) => (row.id === "v26" ? { ...row, status: "ARCHIVED" } : row)); return ok(null); }),
    );
    renderApp("/products/p1");
    const quantity = await screen.findByRole("textbox", { name: "Quantity for size 22" });
    expect(quantity).toHaveValue("3");
    expect(screen.getByRole("textbox", { name: "Price (₹)" })).toHaveValue("499");
    await userEvent.clear(quantity);
    await userEvent.type(quantity, "10");
    await userEvent.click(screen.getByRole("button", { name: "Remove size 26" }));
    expect(screen.getByText(/your shop when you save/)).toHaveTextContent("26");
    await userEvent.click(screen.getByRole("button", { name: "+ Add another size" }));
    await userEvent.keyboard("28{Enter}9");
    // Meanwhile a shopper bought one of size 22: +7 on top of the 2 left makes 9.
    rows[0] = variant("v22", "22", 2);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Saved\. The stock changed while you were editing/)).toBeInTheDocument();
    expect(bodies(calls, "POST", "/adjust")).toEqual([expect.objectContaining({ delta: 7 })]);
    expect(bodies(calls, "POST", "/p1/variants")).toEqual([expect.objectContaining({ sku: "KURTA-28", initial_quantity: 9 })]);
    expect(calls.filter((call) => call.init.method === "DELETE").map((call) => call.url.pathname)).toEqual(["/api/v1/catalogue/variants/v26"]);
    expect(calls.some((call) => call.init.method === "PUT")).toBe(false);
    expect(screen.getByRole("textbox", { name: "Quantity for size 22" })).toHaveValue("9");
    expect(screen.queryByRole("textbox", { name: "Quantity for size 26" })).not.toBeInTheDocument();
  });

  it("starts new products as drafts and previews the first image as primary", async () => {
    mockFetch(me, categories, route("GET", "/catalogue/attributes", () => ok([])));
    renderApp("/products/new");
    await screen.findByRole("textbox", { name: "Name" });
    expect(screen.queryByRole("combobox", { name: "Status" })).not.toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Gender" })).not.toBeInTheDocument();
    Object.defineProperty(URL, "createObjectURL", { configurable: true, value: vi.fn(() => "blob:kurta-preview") });
    await userEvent.upload(screen.getByLabelText("Choose product photos"), new File(["png"], "kurta.png", { type: "image/png" }));
    expect(screen.getByRole("img", { name: "Selected photo 1" })).toHaveAttribute("src", "blob:kurta-preview");
    expect(screen.getByText("Main photo")).toBeInTheDocument();
    expect(screen.queryByRole("textbox", { name: /an image URL/ })).not.toBeInTheDocument();
  });

  it("reorders and removes staged photos and rejects unsupported uploads", async () => {
    mockFetch(me, categories, route("GET", "/catalogue/attributes", () => ok([])));
    renderApp("/products/new");
    await screen.findByRole("textbox", { name: "Name" });
    const first = new File(["a"], "first.png", { type: "image/png" });
    const second = new File(["b"], "second.png", { type: "image/png" });
    await userEvent.upload(screen.getByLabelText("Choose product photos"), [first, second]);
    expect(screen.getByText("Main photo")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Move second.png left" }));
    expect(screen.getByRole("button", { name: "Move second.png left" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Remove second.png" }));
    expect(screen.queryByRole("button", { name: "Remove second.png" })).not.toBeInTheDocument();
    await userEvent.upload(screen.getByLabelText("Choose product photos"), new File(["pdf"], "bad.pdf", { type: "application/pdf" }), { applyAccept: false });
    expect(screen.getByText(/bad.pdf: only JPEG, PNG or WebP photos/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Remove first.png" })).toBeInTheDocument();
  });

  it("keeps the new product unsaved when image upload fails", async () => {
    const { calls } = mockFetch(me,
      route("GET", "/catalogue/categories", () => ok([{ id: "c1", name: "Kurtas", parent_id: null, status: "ACTIVE" }])),
      route("GET", "/catalogue/attributes", () => ok([])),
      route("POST", "/catalogue/images/upload", () => ({ status: 500, body: { success: false, message: "Image upload failed", data: null } })),
    );
    renderApp("/products/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Name" }), "Cotton Kurta");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "c1");
    await userEvent.upload(screen.getByLabelText("Choose product photos"), new File(["png"], "kurta.png", { type: "image/png" }));
    await userEvent.type(screen.getByRole("textbox", { name: "Price (₹)" }), "499");
    await userEvent.type(screen.getByRole("textbox", { name: "Size, row 1" }), "S{Enter}1");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Not everything was saved. Image upload failed/)).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Quantity for size S" })).toHaveValue("1");
    expect(calls.some((call) => call.url.pathname.endsWith("/catalogue/products") && call.init.method === "POST")).toBe(false);
    localStorage.clear();
  });

  it("resolves valid media URLs and replaces failed images with a consistent placeholder", () => {
    const view = render(<ProductImage url="/media/valid.jpg" alt="Kurta" />);
    const image = screen.getByRole("img");
    expect(image).toHaveAttribute("src", "http://localhost:58000/media/valid.jpg");
    fireEvent.error(image);
    expect(screen.getByRole("img", { name: "Product image unavailable" })).toBeInTheDocument();
    view.rerender(<ProductImage url="https://example.com/working.jpg" alt="Kurta" />);
    expect(screen.getByRole("img")).toHaveAttribute("src", "https://example.com/working.jpg");
  });

  it("filters active and draft status across API pages while retaining compact pagination and product links", async () => {
    const data = Array.from({ length: 101 }, (_, index) => product(String(index), {
      status: index % 2 === 0 ? "ACTIVE" : "DRAFT",
      gender: index === 100 ? "MEN" : "WOMEN",
      images: index === 100 ? [{ id: "img1", url: "/media/kurta.jpg", is_primary: true, sort_order: 0 }] : [],
    }));
    const { calls } = mockFetch(me, categories, route("GET", "/catalogue/products", (url) => {
      const current = Number(url.searchParams.get("page") ?? 1);
      const status = url.searchParams.get("status");
      const matching = status ? data.filter((row) => row.status === status) : data;
      return paged(matching.slice((current - 1) * 100, current * 100), current, matching.length);
    }));
    renderApp("/products");
    expect(await screen.findByText("Page 1 of 6 (101 items)")).toBeInTheDocument();
    // Name first (with its category under it); no long product ID column.
    expect(screen.getByRole("columnheader", { name: "Product" })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Product ID" })).not.toBeInTheDocument();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Product status" }), "ACTIVE");
    expect(await screen.findByText("Page 1 of 3 (51 items)")).toBeInTheDocument();
    expect(screen.queryByRole("combobox", { name: "Gender" })).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Product 0" })).toHaveAttribute("href", "/products/0");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Product status" }), "DRAFT");
    expect(await screen.findByText("Page 1 of 3 (50 items)")).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Product status" }), "ARCHIVED");
    expect(await screen.findByText(/No archived products match/)).toBeInTheDocument();
    expect(calls.some((call) => call.url.pathname.endsWith("/catalogue/products") && call.url.searchParams.get("status") === "ARCHIVED")).toBe(true);
    expect(calls.filter((call) => call.url.pathname.endsWith("/catalogue/products")).every((call) => !call.url.searchParams.has("gender"))).toBe(true);
    await userEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(await screen.findByText("Page 1 of 6 (101 items)")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Product status" })).toHaveValue(""));
  });

  it("uses an in-app dialog for unsaved detail changes, tabs and navigation", async () => {
    const existing = product("p1");
    mockFetch(me, categories,
      route("GET", "/catalogue/products/p1", () => ok(existing)), ...noVariants("p1"),
      route("GET", "/catalogue/attributes", () => ok([])),
      route("GET", "/catalogue/products", () => paged([])),
    );
    renderApp("/products/p1");
    const name = await screen.findByRole("textbox", { name: "Name" });
    await userEvent.clear(name);
    await userEvent.type(name, "Edited product");
    await userEvent.click(screen.getByRole("tab", { name: "Related products" }));
    expect(screen.getByRole("dialog", { name: "Unsaved changes" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Details" })).toHaveAttribute("aria-selected", "true");
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Continue editing" }));
    expect(name).toHaveValue("Edited product");
    await userEvent.click(screen.getByRole("link", { name: "Back to products" }));
    expect(screen.getByRole("tab", { name: "Details" })).toHaveAttribute("aria-selected", "true");
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Discard changes" }));
    expect(await screen.findByRole("heading", { name: "Products" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "Unsaved changes" })).not.toBeInTheDocument();
  });

  it("navigates directly from an unchanged new form", async () => {
    localStorage.removeItem("cliq-admin-new-product-form:t1:u1");
    mockFetch(me, categories,
      route("GET", "/catalogue/attributes", () => ok([])),
      route("GET", "/catalogue/products", () => paged([])),
    );
    renderApp("/products/new");
    await screen.findByRole("textbox", { name: "Name" });
    await userEvent.click(screen.getByRole("link", { name: "Back to products" }));
    expect(await screen.findByRole("heading", { name: "Products" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog", { name: "Unsaved changes" })).not.toBeInTheDocument();
  });

  it("guards sidebar navigation from a changed new form", async () => {
    mockFetch(me, categories,
      route("GET", "/catalogue/attributes", () => ok([])),
      route("GET", "/catalogue/products", () => paged([])),
    );
    renderApp("/products/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Name" }), "Unsaved Kurta");
    await userEvent.click(within(screen.getByRole("navigation", { name: "Admin sections" })).getByRole("link", { name: "Products" }));
    expect(screen.getByRole("dialog", { name: "Not saved as a draft yet" })).toBeInTheDocument();
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Leave for now" }));
    expect(await screen.findByRole("heading", { name: "Products" })).toBeInTheDocument();
    expect(JSON.parse(localStorage.getItem("cliq-admin-new-product-form:t1:u1") ?? "{}").text?.name).toBe("Unsaved Kurta");
    localStorage.clear();
  });

  it("saves a filled-in new product as a draft when its maker leaves, instead of losing it", async () => {
    localStorage.clear();
    const created = product("p9", { name: "Linen Kurta", status: "DRAFT" });
    const { calls } = mockFetch(me,
      route("GET", "/catalogue/categories", () => ok([{ id: "c1", name: "Kurtas", parent_id: null, status: "ACTIVE" }])),
      route("GET", "/catalogue/attributes", () => ok([])),
      route("POST", "/catalogue/images/upload", () => ok({ url: "/media/linen.jpg" })),
      route("POST", "/catalogue/products", () => ok(created)),
      route("GET", "/catalogue/products", () => paged([created])),
    );
    renderApp("/products/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Name" }), "Linen Kurta");
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Category" }), "c1");
    await userEvent.upload(screen.getByLabelText("Choose product photos"), new File(["png"], "linen.png", { type: "image/png" }));
    await userEvent.click(screen.getByRole("link", { name: "Back to products" }));
    expect(await screen.findByRole("heading", { name: "Products" })).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    const posted = calls.find((call) => call.init.method === "POST" && call.url.pathname.endsWith("/catalogue/products"));
    expect(JSON.parse(posted!.init.body as string)).toMatchObject({ name: "Linen Kurta", status: "DRAFT", images: [{ url: "/media/linen.jpg", is_primary: true }] });
    expect(localStorage.getItem("cliq-admin-new-product-form:t1:u1")).toBeNull();
  });

  it("brings back a kept new product, and Start fresh clears it", async () => {
    localStorage.setItem("cliq-admin-new-product-form:t1:u1", JSON.stringify({
      text: { name: "Kept Kurta" }, categoryId: "", featured: false, slug: "",
      chart: { enabled: false, unit: "in", measurements: [], rows: [], note: "" },
    }));
    mockFetch(me, categories, route("GET", "/catalogue/attributes", () => ok([])));
    renderApp("/products/new");
    expect(await screen.findByRole("textbox", { name: "Name" })).toHaveValue("Kept Kurta");
    await userEvent.click(screen.getByRole("button", { name: "Start fresh" }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Name" })).toHaveValue(""));
    expect(localStorage.getItem("cliq-admin-new-product-form:t1:u1")).toBeNull();
  });

  it("warns on browser unload only while the product form has unsaved changes", async () => {
    localStorage.removeItem("cliq-admin-new-product-form:t1:u1");
    mockFetch(me, categories, route("GET", "/catalogue/attributes", () => ok([])));
    renderApp("/products/new");
    const name = await screen.findByRole("textbox", { name: "Name" });
    const cleanUnload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(cleanUnload);
    expect(cleanUnload.defaultPrevented).toBe(false);
    await userEvent.type(name, "Kurta");
    const dirtyUnload = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(dirtyUnload);
    expect(dirtyUnload.defaultPrevented).toBe(true);
    localStorage.removeItem("cliq-admin-new-product-form:t1:u1");
  });

  it("keeps a changed new form on backdrop and Continue editing, then leaves through Cancel keeping it", async () => {
    mockFetch(me, categories,
      route("GET", "/catalogue/attributes", () => ok([])),
      route("GET", "/catalogue/products", () => paged([])),
    );
    renderApp("/products/new");
    const name = await screen.findByRole("textbox", { name: "Name" });
    await userEvent.type(name, "Unsaved Kurta");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.getByRole("dialog", { name: "Not saved as a draft yet" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("dialog", { name: "Not saved as a draft yet" }).parentElement!);
    expect(screen.queryByRole("dialog", { name: "Not saved as a draft yet" })).not.toBeInTheDocument();
    expect(name).toHaveValue("Unsaved Kurta");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Continue editing" }));
    expect(name).toHaveValue("Unsaved Kurta");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Leave for now" }));
    expect(await screen.findByRole("heading", { name: "Products" })).toBeInTheDocument();
    expect(JSON.parse(localStorage.getItem("cliq-admin-new-product-form:t1:u1") ?? "{}").text?.name).toBe("Unsaved Kurta");
    localStorage.removeItem("cliq-admin-new-product-form:t1:u1");
  });

  it("does not create a product until explicit submission and keeps unsaved fields on this computer", async () => {
    localStorage.clear();
    const { calls } = mockFetch(me, categories, route("GET", "/catalogue/attributes", () => ok([])));
    const app = renderApp("/products/new");
    await userEvent.type(await screen.findByRole("textbox", { name: "Name" }), "Unsaved Kurta");
    expect(calls.some((call) => call.init.method === "POST" && call.url.pathname.endsWith("/catalogue/products"))).toBe(false);
    app.unmount();
    expect(JSON.parse(localStorage.getItem("cliq-admin-new-product-form:t1:u1") ?? "{}").text?.name).toBe("Unsaved Kurta");
    renderApp("/products/new");
    expect(await screen.findByRole("textbox", { name: "Name" })).toHaveValue("Unsaved Kurta");
    localStorage.removeItem("cliq-admin-new-product-form:t1:u1");
  });

  it("archives through the API and refreshes the list", async () => {
    let archived = false;
    const { calls } = mockFetch(me, categories,
      route("GET", "/catalogue/products", () => paged(archived ? [] : [product("p1")])) ,
      route("DELETE", "/catalogue/products/p1", () => { archived = true; return ok(null); }),
    );
    renderApp("/products");
    await screen.findByRole("link", { name: "Product p1" });
    await userEvent.click(screen.getByRole("button", { name: "Archive" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archive" }));
    await waitFor(() => expect(calls.some((call) => call.init.method === "DELETE" && call.url.pathname.endsWith("/catalogue/products/p1"))).toBe(true));
    await waitFor(() => expect(screen.queryByRole("link", { name: "Product p1" })).not.toBeInTheDocument());
    expect(screen.getByRole("link", { name: "View archived product" })).toHaveAttribute("href", "/products/p1");
  });

  it("keeps a product visible and reports an archive failure", async () => {
    mockFetch(me, categories,
      route("GET", "/catalogue/products", () => paged([product("p1")])),
      route("DELETE", "/catalogue/products/p1", () => ({ status: 409, body: { detail: "Product cannot be archived" } })),
    );
    renderApp("/products");
    await screen.findByRole("link", { name: "Product p1" });
    await userEvent.click(screen.getByRole("button", { name: "Archive" }));
    await userEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Archive" }));
    expect(await screen.findByRole("link", { name: "Product p1" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "View archived product" })).not.toBeInTheDocument();
    expect(await screen.findByText(/Could not archive/)).toBeInTheDocument();
  });

  it("requests, paginates and links archived products from the listing API", async () => {
    const archived = Array.from({ length: 21 }, (_, index) => product(`archived-${index}`, { status: "ARCHIVED" }));
    const { calls } = mockFetch(me, categories, route("GET", "/catalogue/products", (url) => paged(url.searchParams.get("status") === "ARCHIVED" ? archived : [])));
    renderApp("/products?status=ARCHIVED");
    await screen.findByRole("link", { name: "Product archived-0" });
    expect(calls.some((call) => call.url.searchParams.get("status") === "ARCHIVED")).toBe(true);
    expect(screen.getByText("Page 1 of 2 (21 items)")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Product archived-0" })).toHaveAttribute("href", "/products/archived-0");
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByRole("link", { name: "Product archived-20" })).toHaveAttribute("href", "/products/archived-20");
  });
});
