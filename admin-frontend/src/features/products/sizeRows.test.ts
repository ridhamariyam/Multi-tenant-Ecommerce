import { beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "../../api/variants";
import type { Product, Variant } from "../../types/catalogue";
import { saveSizes } from "./saveSizes";
import { duplicateErrors, matchToSaved, newGroup, newRow, parsePrice, removedVariants, restoreVariants, sizeProblems, sizesFrom } from "./sizeRows";
import type { SizesState } from "./sizeRows";
import { skuForSize, splitSizes } from "./sizes";

vi.mock("../../api/variants");
const mocked = vi.mocked(api);
beforeEach(() => vi.resetAllMocks());

const product = { id: "p", slug: "tee", options: [{ id: "o", name: "Size", position: 0 }] } as unknown as Product;
const variant = (id: string, options: Record<string, string>, quantity: number, overrides: Partial<Variant> = {}) => ({
  id, sku: id.toUpperCase(), name: Object.values(options).join(" / ") || "Standard", price: "439.00", status: "ACTIVE", options,
  sale_price: null, inventory: { sellable_quantity: quantity, reserved_quantity: 0 }, ...overrides,
}) as unknown as Variant;
const typed = (state: SizesState) => state.groups.map((g) => [g.colour, g.rows.map((r) => [r.size, r.qty, r.price])]);
const setQty = (state: SizesState, ...quantities: string[]): SizesState => ({
  ...state, groups: state.groups.map((g) => ({ ...g, rows: g.rows.map((r, i) => ({ ...r, qty: quantities[i] ?? r.qty })) })),
});

describe("opening a saved product", () => {
  it("shows sizes in order with their quantities and leaves removed sizes out", () => {
    const state = sizesFrom([variant("l", { Size: "L" }, 2), variant("s", { Size: "S" }, 0), variant("m", { Size: "M" }, 4, { price: "500.00" }), variant("x", { Size: "XL" }, 9, { status: "ARCHIVED" })]);
    expect(typed(state)).toEqual([["", [["S", "0", ""], ["M", "4", "500"], ["L", "2", ""]]]]);
    expect(state).toMatchObject({ price: "439", ownPrices: true, noSizes: false, hasColours: false });
    expect(sizeProblems(state)).toEqual({});
  });

  it("groups by colour, and shows one quantity for a product without sizes", () => {
    expect(typed(sizesFrom([variant("a", { Color: "Red", Size: "S" }, 1), variant("b", { Color: "Blue", Size: "S" }, 2)]))).toEqual([["Red", [["S", "1", ""]]], ["Blue", [["S", "2", ""]]]]);
    const plain = sizesFrom([variant("a", {}, 6)]);
    expect(plain.noSizes).toBe(true);
    expect(plain.groups[0].single.qty).toBe("6");
  });

  it("separates sizes saved as one, asking for each quantity; the first keeps its variant and SKU", async () => {
    const joined = variant("v1", { Size: "22,24,26" }, 10, { sku: "TEE", name: "22,24,26" });
    const state = sizesFrom([joined]);
    expect(typed(state)).toEqual([["", [["22", "", ""], ["24", "", ""], ["26", "", ""]]]]);
    expect(Object.keys(sizeProblems(state))).toHaveLength(3);
    mocked.createVariant.mockResolvedValue({ data: joined } as never);
    await saveSizes(product, setQty(state, "4", "5", "1"), [joined]);
    expect(mocked.adjustStock).toHaveBeenCalledWith("v1", -6, "ADJUSTMENT", expect.any(String));
    expect(mocked.updateVariant).toHaveBeenCalledWith("v1", { name: "22", options: [{ name: "Size", value: "22" }] });
    expect(mocked.createVariant.mock.calls.map(([, d]) => [d.sku, d.initial_quantity])).toEqual([["TEE-24", 5], ["TEE-26", 1]]);
    expect(mocked.archiveVariant).not.toHaveBeenCalled();
  });
});

describe("saving", () => {
  it("sends nothing for untouched sizes", async () => {
    const saved = [variant("a", { Size: "S", Material: "Silk" }, 1), variant("b", { Size: "M" }, 2)];
    await saveSizes(product, sizesFrom(saved), saved);
    for (const call of [mocked.adjustStock, mocked.updateVariant, mocked.createVariant, mocked.archiveVariant]) expect(call).not.toHaveBeenCalled();
  });

  it("brings a removed size back with its old SKU instead of making a new one", async () => {
    const old = variant("a", { Size: "S" }, 1, { status: "ARCHIVED" });
    const state: SizesState = { noSizes: false, hasColours: false, ownPrices: false, price: "439", groups: [newGroup("", [newRow({ size: "s", qty: "3" })])] };
    await saveSizes(product, state, [old]);
    expect(mocked.createVariant).not.toHaveBeenCalled();
    expect(mocked.adjustStock).toHaveBeenCalledWith("a", 2, "ADJUSTMENT", expect.any(String));
    expect(mocked.updateVariant).toHaveBeenCalledWith("a", expect.objectContaining({ status: "ACTIVE" }));
  });

  it("asks again when stock moved under a changed number, and adopts a size created by a lost save", () => {
    const state = setQty(sizesFrom([variant("a", { Size: "S" }, 5), variant("b", { Size: "M" }, 5)]), "8");
    state.groups[0].rows.push(newRow({ size: "L", qty: "1" }));
    const { state: next, changed } = matchToSaved(state, [variant("a", { Size: "S" }, 4), variant("b", { Size: "M" }, 3), variant("c", { Size: "L" }, 1)]);
    expect(changed).toBe(true);
    expect(next.groups[0].rows.map((r) => [r.variant?.id, r.qty, !!r.note])).toEqual([["a", "8", true], ["b", "3", false], ["c", "1", false]]);
  });
});

describe("checks", () => {
  it("removes and restores sizes", () => {
    const saved = [variant("a", { Size: "S" }, 1), variant("b", { Size: "M" }, 2)];
    const state = sizesFrom(saved);
    const without = { ...state, groups: [{ ...state.groups[0], rows: state.groups[0].rows.slice(1) }] };
    expect(removedVariants(without, saved).map((v) => v.id)).toEqual(["a"]);
    expect(typed(restoreVariants(without, removedVariants(without, saved)))).toEqual(typed(state));
  });

  it("flags repeated sizes, bad quantities and a price under the sale price", () => {
    const state = sizesFrom([variant("a", { Size: "S" }, 1, { sale_price: "439.00" as never })]);
    state.groups[0].rows.push(newRow({ size: "s ", qty: "1.5" }));
    const [first, second] = state.groups[0].rows;
    expect(Object.keys(duplicateErrors(state))).toEqual([`${second.key}:size`]);
    expect(sizeProblems(state)).toMatchObject({ price: expect.stringContaining("on sale"), [`${second.key}:qty`]: "Use a whole number, like 5." });
    expect(sizeProblems(state)[`${first.key}:qty`]).toBeUndefined();
  });

  it("reads prices and sizes the way people type them", () => {
    expect(["499", "₹1,499.50", "0", "abc", "1.234", ""].map(parsePrice)).toEqual([499, 1499.5, null, null, null, null]);
    expect(splitSizes("22, 24,,26 ,24")).toEqual(["22", "24", "26"]);
    expect(skuForSize("TEE", "UK 8.5")).toBe("TEE-UK-8-5");
  });
});
