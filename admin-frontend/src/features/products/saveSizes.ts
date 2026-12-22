import { ApiError, fetchAllPages } from "../../api/client";
import { adjustStock, archiveVariant, createVariant, listVariants, updateVariant } from "../../api/variants";
import type { Product, Variant, VariantInput } from "../../types/catalogue";
import { allRows, findRemoved, optionsFor, removedVariants, rowLabel, rowPrice, sellable, sizeOf } from "./sizeRows";
import type { SizesState } from "./sizeRows";
import { skuForSize, splitSizes } from "./sizes";

const MAX_SKU_LENGTH = 64;
const LOW_STOCK_ALERT = 5;
const STANDARD = "Standard";

export const listAllVariants = (productId: string) => fetchAllPages((page) => listVariants(productId, page), "sizes");

/** The text before the size in this product's SKUs ("TEE" in TEE-22), else its slug. */
function skuBase(product: Product, variants: Variant[], hasColours: boolean): string {
  if (!hasColours) {
    for (const variant of variants) {
      const size = sizeOf(variant);
      if (splitSizes(size).length > 1) return variant.sku;
      const suffix = skuForSize("", size);
      if (suffix && variant.sku.endsWith(suffix) && variant.sku.length > suffix.length) return variant.sku.slice(0, -suffix.length);
    }
  }
  return product.slug.toUpperCase();
}

function skuFor(base: string, parts: string[], attempt: number): string {
  const suffix = parts.reduce((sku, part) => skuForSize(sku, part.slice(0, 20)), "") + (attempt > 1 ? `-${attempt}` : "");
  return base.slice(0, MAX_SKU_LENGTH - suffix.length).replace(/[-_]+$/, "") + suffix;
}

async function addVariant(product: Product, base: string, parts: string[], taken: Set<string>, data: Omit<VariantInput, "sku">, quantity: number) {
  for (let attempt = 1; ; attempt += 1) {
    const sku = skuFor(base, parts, attempt);
    if (taken.has(sku)) continue;
    taken.add(sku);
    try {
      return await createVariant(product.id, { ...data, sku, initial_quantity: quantity, low_stock_threshold: LOW_STOCK_ALERT });
    } catch (error) {
      if (!(error instanceof ApiError && error.code === "SKU_TAKEN") || attempt >= 50) throw error;
    }
  }
}

const sameOptions = (variant: Variant, options: { name: string; value: string }[]) =>
  Object.keys(variant.options).length === options.length && options.every(({ name, value }) => variant.options[name] === value);

/**
 * Save the size list. Only what was changed is sent:
 * - stock goes as the DIFFERENCE typed (+5, -2), never as a total, so an order placed while the
 *   form was open is still counted;
 * - a saved size keeps its variant and SKU, also when renamed;
 * - a removed size is archived last: past orders keep pointing at it.
 */
export async function saveSizes(product: Product, state: SizesState, variants: Variant[]): Promise<void> {
  const base = skuBase(product, variants, state.hasColours);
  const taken = new Set(variants.map((variant) => variant.sku));

  for (const { group, row } of allRows(state)) {
    const price = rowPrice(state, row)!.toFixed(2);
    const quantity = Number(row.qty);
    const options = optionsFor(state, group, row, product);
    const name = (rowLabel(state, group, row) || STANDARD).slice(0, 150);
    const back = row.variant ? undefined : findRemoved(state, group, row, variants);
    const saved = row.variant ?? back;

    if (!saved) {
      await addVariant(product, base, [state.hasColours ? group.colour.trim() : "", state.noSizes ? "" : row.size.trim()], taken,
        { name, price, status: "ACTIVE", options, sale_price: null, sale_starts_at: null, sale_ends_at: null }, quantity);
      continue;
    }

    // Stock first: a size never shows with an old number.
    const difference = quantity - sellable(saved);
    if (difference) await adjustStock(saved.id, difference, "ADJUSTMENT", "Changed on the product page");
    const changes: Partial<VariantInput> = {};
    if (back) Object.assign(changes, { status: "ACTIVE", sale_price: null });
    if (Number(saved.price) !== Number(price)) changes.price = price;
    if (!sameOptions(saved, options)) {
      changes.options = options;
      // A name made from the old size and colour is made again; one the store typed stays.
      const madeUp = [Object.values(saved.options).join(" / "), Object.values(saved.options).reverse().join(" / "), STANDARD];
      if (madeUp.includes(saved.name)) changes.name = name;
    }
    if (Object.keys(changes).length) await updateVariant(saved.id, changes);
  }

  for (const variant of removedVariants(state, variants)) await archiveVariant(variant.id);
}
