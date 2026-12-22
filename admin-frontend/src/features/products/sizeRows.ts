import type { Product, Variant } from "../../types/catalogue";
import { splitSizes } from "./sizes";

// The "Sizes & quantity" list of the product form: one row per size, each with its own quantity,
// inside one group per colour (a product without colours has a single, unnamed group).
// Rows keep the variant they came from, so saving changes it instead of making a new one.

export interface SizeRow {
  key: number;
  size: string;
  qty: string;
  /** Used only while "Different price for some sizes" is open; blank = the product's price. */
  price: string;
  variant: Variant | null;
  note: string | null;
}

export interface ColourGroup {
  key: number;
  colour: string;
  rows: SizeRow[];
  /** The one quantity box shown instead of `rows` when the product has no sizes. */
  single: SizeRow;
}

export interface SizesState {
  noSizes: boolean;
  hasColours: boolean;
  ownPrices: boolean;
  price: string;
  groups: ColourGroup[];
}

export type SizeErrors = Record<string, string>;

const MAX_QUANTITY = 999999;
const MAX_OPTION_LENGTH = 100;
const LETTER_SIZES = ["XXXS", "XXS", "XS", "S", "M", "L", "XL", "XXL", "2XL", "XXXL", "3XL", "4XL", "5XL", "6XL"];

let lastKey = 0;
export const newRow = (values: Partial<SizeRow> = {}): SizeRow => ({ size: "", qty: "", price: "", variant: null, note: null, ...values, key: ++lastKey });
export const newGroup = (colour = "", rows: SizeRow[] = [newRow()], single: SizeRow = newRow()): ColourGroup => ({ key: ++lastKey, colour, rows, single });
export const emptySizes = (): SizesState => ({ noSizes: false, hasColours: false, ownPrices: false, price: "", groups: [newGroup()] });

const isSize = (name: string) => name.toLowerCase() === "size";
const isColour = (name: string) => /^colou?r$/i.test(name);
const optionOf = (variant: Variant, matches: (name: string) => boolean) =>
  Object.entries(variant.options).find(([name]) => matches(name))?.[1] ?? "";
export const sizeOf = (variant: Variant) => optionOf(variant, isSize);
export const colourOf = (variant: Variant) => optionOf(variant, isColour);
/** Options the form has no box for (e.g. Material): shown, and always kept as they are. */
export const otherOptions = (variant: Variant | null) =>
  Object.entries(variant?.options ?? {}).filter(([name]) => !isSize(name) && !isColour(name));

/** What shoppers can still buy: units held for open orders are not in it. */
export const sellable = (variant: Variant) => variant.inventory?.sellable_quantity ?? 0;
const tidyPrice = (price: string) => price.replace(/\.00?$/, "");

const sizeRank = (size: string) => LETTER_SIZES.indexOf(size.trim().toUpperCase());
function bySize(a: SizeRow, b: SizeRow) {
  const [x, y] = [sizeRank(a.size), sizeRank(b.size)];
  if (x >= 0 && y >= 0) return x - y;
  return a.size.localeCompare(b.size, undefined, { numeric: true });
}

/** The rows a variant fills. "22,24,26" saved as ONE size becomes a row each; the first keeps the variant. */
function rowsFrom(variant: Variant, price: string): SizeRow[] {
  const size = sizeOf(variant);
  const parts = splitSizes(size);
  if (parts.length > 1) {
    return parts.map((part, index) => index === 0
      ? newRow({ size: part, price, variant, note: `This was saved as one size, “${size}”, with ${sellable(variant)} in stock. Enter how many you have of each size.` })
      : newRow({ size: part, price }));
  }
  return [newRow({ size, price, variant, qty: String(sellable(variant)) })];
}

/** The form for a saved product. Removed (archived) sizes are left out. */
export function sizesFrom(variants: Variant[]): SizesState {
  const live = variants.filter((variant) => variant.status !== "ARCHIVED");
  if (live.length === 0) return emptySizes();

  const counts = new Map<number, number>();
  for (const variant of live) counts.set(Number(variant.price), (counts.get(Number(variant.price)) ?? 0) + 1);
  const common = [...counts].sort((a, b) => b[1] - a[1])[0][0];
  const main = live.find((variant) => Number(variant.price) === common)!.price;
  const ownPrice = (variant: Variant) => (Number(variant.price) === common ? "" : tidyPrice(variant.price));

  const byColour = new Map<string, { colour: string; variants: Variant[] }>();
  for (const variant of live) {
    const colour = colourOf(variant);
    const group = byColour.get(colour.toLowerCase()) ?? { colour, variants: [] };
    group.variants.push(variant);
    byColour.set(colour.toLowerCase(), group);
  }
  const colours = [...byColour.values()];
  const noSizes = colours.every((group) => group.variants.length === 1 && !sizeOf(group.variants[0]) && otherOptions(group.variants[0]).length === 0);

  return {
    noSizes,
    hasColours: colours.some((group) => group.colour !== ""),
    ownPrices: counts.size > 1,
    price: tidyPrice(main),
    groups: colours.map((group) => {
      const rows = group.variants.flatMap((variant) => rowsFrom(variant, ownPrice(variant)));
      return noSizes ? newGroup(group.colour, [newRow()], rows[0]) : newGroup(group.colour, rows.sort(bySize));
    }),
  };
}

const isBlank = (row: SizeRow) => !row.variant && !row.size.trim() && !row.qty.trim() && !row.price.trim();

/** The rows that count: blank extra rows (an "Add another size" never filled in) are ignored. */
export function rowsIn(state: SizesState, group: ColourGroup): SizeRow[] {
  if (state.noSizes) return [group.single];
  const filled = group.rows.filter((row) => !isBlank(row));
  return filled.length ? filled : group.rows.slice(0, 1);
}
export const allRows = (state: SizesState) => state.groups.flatMap((group) => rowsIn(state, group).map((row) => ({ group, row })));

/** The sizes typed so far, each once, for the size chart. */
export function sizeNames(state: SizesState): string[] {
  return state.noSizes ? [] : splitSizes(allRows(state).map(({ row }) => row.size).join(","));
}

/** Saved sizes that are no longer in the list: they leave the shop on save. */
export function removedVariants(state: SizesState, variants: Variant[]): Variant[] {
  const kept = new Set(allRows(state).map(({ row }) => row.variant?.id));
  return variants.filter((variant) => variant.status !== "ARCHIVED" && !kept.has(variant.id));
}

/** Put removed sizes back where they were. */
export function restoreVariants(state: SizesState, variants: Variant[]): SizesState {
  const groups = state.groups.map((group) => ({ ...group, rows: group.rows.filter((row) => !isBlank(row)) }));
  let hasColours = state.hasColours;
  for (const variant of variants) {
    const rows = rowsFrom(variant, Number(variant.price) === parsePrice(state.price) ? "" : tidyPrice(variant.price));
    const colour = colourOf(variant);
    if (colour) hasColours = true;
    const home = groups.find((group) => group.colour.trim().toLowerCase() === colour.toLowerCase()) ?? (colour ? undefined : groups[0]);
    if (home) home.rows = [...home.rows, ...rows].sort(bySize);
    else groups.push(newGroup(colour, rows));
  }
  return { ...state, hasColours, ownPrices: state.ownPrices || groups.some((g) => g.rows.some((r) => r.price)), groups: groups.map((g) => (g.rows.length ? g : { ...g, rows: [newRow()] })) };
}

/** "1,499.50" or "₹1499.5" -> 1499.5; null when it is not a price. */
export function parsePrice(text: string): number | null {
  const plain = text.replace(/[₹\s]/g, "");
  if (!/^(\d+|\d{1,3}(,\d{2,3})+)(\.\d{1,2})?$/.test(plain)) return null;
  const value = Number(plain.replaceAll(",", ""));
  return value > 0 && value < 1e10 ? value : null;
}

/** With a single quantity box there is nothing to price differently. */
export const canPriceEach = (state: SizesState) => !state.noSizes || state.hasColours;
export function rowPrice(state: SizesState, row: SizeRow): number | null {
  const own = state.ownPrices && canPriceEach(state) && row.price.trim();
  return parsePrice(own ? row.price : state.price);
}

export const rowLabel = (state: SizesState, group: ColourGroup, row: SizeRow) =>
  [state.noSizes ? "" : row.size.trim(), state.hasColours ? group.colour.trim() : ""].filter(Boolean).join(" / ");

const rowKey = (state: SizesState, group: ColourGroup, row: SizeRow) => JSON.stringify([
  state.noSizes ? "" : row.size.trim().toLowerCase(),
  state.hasColours ? group.colour.trim().toLowerCase() : "",
  otherOptions(row.variant),
]);
const variantKey = (variant: Variant) => JSON.stringify([sizeOf(variant).toLowerCase(), colourOf(variant).toLowerCase(), otherOptions(variant)]);

/** Repeated sizes and colours: shown straight away, not only after Save. */
export function duplicateErrors(state: SizesState): SizeErrors {
  const errors: SizeErrors = {};
  if (state.hasColours) {
    const colours = new Set<string>();
    for (const group of state.groups) {
      const colour = group.colour.trim();
      if (colour && colours.has(colour.toLowerCase())) errors[`${group.key}:colour`] = `You already added ${colour}. Use a different colour or remove this one.`;
      colours.add(colour.toLowerCase());
    }
  }
  if (state.noSizes) return errors;
  for (const group of state.groups) {
    const seen = new Set<string>();
    for (const row of rowsIn(state, group)) {
      if (!row.size.trim()) continue;
      const key = rowKey(state, group, row);
      if (seen.has(key)) errors[`${row.key}:size`] = `You already added size ${row.size.trim()}. Change it or remove this row.`;
      seen.add(key);
    }
  }
  return errors;
}

/** Everything that stops the sizes and price from being saved, by field. */
export function sizeProblems(state: SizesState): SizeErrors {
  const errors = duplicateErrors(state);
  const rows = allRows(state);
  const everyRowPriced = state.ownPrices && canPriceEach(state) && rows.every(({ row }) => row.price.trim());
  if (!everyRowPriced && parsePrice(state.price) === null) {
    errors.price = state.price.trim() ? "Enter the price as a number above 0, like 499." : "Enter the price.";
  }
  if (state.hasColours) for (const group of state.groups) {
    if (!group.colour.trim()) errors[`${group.key}:colour`] = "Enter the colour.";
    else if (group.colour.trim().length > MAX_OPTION_LENGTH) errors[`${group.key}:colour`] = "This colour name is too long.";
  }
  for (const { row } of rows) {
    const size = row.size.trim();
    if (!state.noSizes && !size && otherOptions(row.variant).length === 0) errors[`${row.key}:size`] = "Enter the size.";
    if (!state.noSizes && size.length > MAX_OPTION_LENGTH) errors[`${row.key}:size`] = "This size is too long.";
    const qty = row.qty.trim();
    if (!qty) errors[`${row.key}:qty`] = "Enter how many you have. 0 means out of stock.";
    else if (!/^\d+$/.test(qty)) errors[`${row.key}:qty`] = "Use a whole number, like 5.";
    else if (Number(qty) > MAX_QUANTITY) errors[`${row.key}:qty`] = "This number is too big.";

    const own = !!(state.ownPrices && canPriceEach(state) && row.price.trim());
    const price = rowPrice(state, row);
    if (own && price === null) errors[`${row.key}:price`] = "Enter the price as a number above 0, like 499.";
    const sale = row.variant?.sale_price;
    if (price !== null && sale && price <= Number(sale)) {
      errors[own ? `${row.key}:price` : "price"] = `${size ? `Size ${size}` : "This product"} is on sale for ₹${tidyPrice(sale)}, so the price must be higher than that.`;
    }
  }
  return errors;
}

/** Same typing = same text, whatever the row keys are. */
export const sizesSignature = (state: SizesState) => JSON.stringify([
  state.noSizes, state.hasColours, state.ownPrices, state.price,
  state.groups.map((group) => [group.colour, [group.single, ...group.rows].map((row) => [row.size, row.qty, row.price, row.variant?.id ?? null])]),
]);
export const isUntouched = (state: SizesState) => sizesSignature(state) === sizesSignature(emptySizes());

/** A copy kept in the browser: the row keys start again, and a damaged copy is ignored. */
export function readKeptSizes(kept: SizesState | null | undefined): SizesState | null {
  if (!kept?.groups?.length) return null;
  return {
    ...emptySizes(),
    ...kept,
    groups: kept.groups.map((group) => newGroup(group.colour, group.rows.map((row) => newRow(row)), newRow(group.single))),
  };
}

/**
 * Line the typed rows up with what is saved now: after a save stopped part-way, or when a sale
 * changed the stock. Rows whose size got created meanwhile take that variant over, so trying
 * again never creates a size twice. `changed` = a number needs another look before saving.
 */
export function matchToSaved(state: SizesState, variants: Variant[]): { state: SizesState; changed: boolean } {
  const live = variants.filter((variant) => variant.status !== "ARCHIVED");
  const claimed = new Set(allRows(state).map(({ row }) => row.variant?.id));
  let changed = false;
  const match = (group: ColourGroup, row: SizeRow): SizeRow => {
    if (!row.variant) {
      const key = rowKey(state, group, row);
      const found = live.find((variant) => !claimed.has(variant.id) && variantKey(variant) === key);
      if (!found) return row;
      claimed.add(found.id);
      return { ...row, variant: found };
    }
    const fresh = live.find((variant) => variant.id === row.variant!.id);
    if (!fresh) return { ...row, variant: null };
    const [before, now] = [sellable(row.variant), sellable(fresh)];
    if (before === now || row.qty.trim() === String(now)) return { ...row, variant: fresh, note: before === now ? row.note : null };
    if (row.qty.trim() === String(before)) return { ...row, variant: fresh, qty: String(now), note: null };
    changed = true;
    return { ...row, variant: fresh, note: `The stock changed while you were editing: ${now} left now. Check your number, then save again.` };
  };
  return {
    state: { ...state, groups: state.groups.map((group) => (state.noSizes ? { ...group, single: match(group, group.single) } : { ...group, rows: group.rows.map((row) => match(group, row)) })) },
    changed,
  };
}

/** The variant options a row stands for, using the product's own option names. */
export function optionsFor(state: SizesState, group: ColourGroup, row: SizeRow, product: Pick<Product, "options">) {
  const named = (matches: (name: string) => boolean, fallback: string) => product.options.find((option) => matches(option.name))?.name ?? fallback;
  const size = state.noSizes ? "" : row.size.trim();
  const colour = state.hasColours ? group.colour.trim() : "";
  return [
    ...(size ? [{ name: named(isSize, "Size"), value: size }] : []),
    ...(colour ? [{ name: named(isColour, "Color"), value: colour }] : []),
    ...otherOptions(row.variant).map(([name, value]) => ({ name, value })),
  ];
}

/** A size that was removed earlier and is being added again: it comes back with its SKU. */
export const findRemoved = (state: SizesState, group: ColourGroup, row: SizeRow, variants: Variant[]) =>
  variants.find((variant) => variant.status === "ARCHIVED" && variantKey(variant) === rowKey(state, group, row));
