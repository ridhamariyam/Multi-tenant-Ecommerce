import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../api/variants";
import type { ApiResponse } from "../../types/api";
import type { Variant } from "../../types/catalogue";
import VariantSection from "./VariantSection";
import { skuForSize, splitSizes } from "./sizes";

vi.mock("../../api/variants");
const mocked = vi.mocked(api);
const joined = {
  id: "v1", sku: "TEE", name: "22,24,26", price: "439.00", status: "ACTIVE", options: { Size: "22,24,26" },
  sale_price: null, sale_starts_at: null, sale_ends_at: null, is_on_sale: false, inventory: null,
} as unknown as Variant;

const reply = <T,>(data: T) => ({ success: true, message: "", data, meta: null }) as unknown as ApiResponse<T>;

beforeEach(() => {
  vi.resetAllMocks();
  mocked.listVariants.mockResolvedValue(reply([joined]));
  mocked.createVariant.mockResolvedValue(reply(joined));
  mocked.updateVariant.mockResolvedValue(reply(joined));
});

describe("several sizes typed together", () => {
  it("splits on commas, dropping blanks and repeats", () => {
    expect(splitSizes("22, 24,,26 ,24")).toEqual(["22", "24", "26"]);
    expect(splitSizes("Free size")).toEqual(["Free size"]);
    expect(skuForSize("TEE", "UK 8.5")).toBe("TEE-UK-8-5");
  });

  it("adds one variant per size, each with its own stock", async () => {
    const user = userEvent.setup();
    render(<VariantSection productId="p" canManage />);
    await user.click(await screen.findByRole("button", { name: "Add variant" }));
    await user.type(screen.getByLabelText("SKU"), "tee");
    await user.type(screen.getByLabelText("Size"), "22, 24");
    await user.type(screen.getByLabelText("Price (₹)"), "439");
    await user.click(screen.getByRole("button", { name: "Save 2 sizes" }));
    expect(mocked.createVariant).not.toHaveBeenCalled(); // stock for each size is needed first
    await user.type(screen.getByLabelText("Stock for 22"), "3");
    await user.type(screen.getByLabelText("Stock for 24"), "0");
    await user.click(screen.getByRole("button", { name: "Save 2 sizes" }));
    await waitFor(() => expect(mocked.createVariant).toHaveBeenCalledTimes(2));
    expect(mocked.createVariant.mock.calls.map(([, d]) => [d.sku, d.name, d.options, d.initial_quantity])).toEqual([
      ["TEE-22", "22", [{ name: "Size", value: "22" }], 3],
      ["TEE-24", "24", [{ name: "Size", value: "24" }], 0],
    ]);
  });

  it("separates an existing joined size, and a retry never creates a size twice", async () => {
    const user = userEvent.setup();
    mocked.createVariant.mockResolvedValueOnce(reply(joined)).mockRejectedValueOnce(new Error("offline"));
    render(<VariantSection productId="p" canManage />);
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    for (const [size, stock] of [["22", "4"], ["24", "5"], ["26", "1"]]) await user.type(screen.getByLabelText(`Stock for ${size}`), stock);
    await user.click(screen.getByRole("button", { name: "Save 3 sizes" }));
    await screen.findByText(/offline/);
    expect(mocked.updateVariant).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Save 3 sizes" }));
    await waitFor(() => expect(mocked.setStock).toHaveBeenCalledWith("v1", 4, "Sizes separated"));
    expect(mocked.createVariant.mock.calls.map(([, d]) => d.sku)).toEqual(["TEE-24", "TEE-26", "TEE-26"]);
    expect(mocked.updateVariant).toHaveBeenCalledWith("v1", expect.objectContaining({ sku: "TEE", name: "22", options: [{ name: "Size", value: "22" }] }));
  });
});
