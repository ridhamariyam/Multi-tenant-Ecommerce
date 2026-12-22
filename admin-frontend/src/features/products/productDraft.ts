import type { SizesState } from "./sizeRows";

// A new product being typed is kept on this computer (localStorage), so it is
// not lost when the page is left, the tab closes or the session runs out. It is
// forgotten once the product is created (as a draft or by "Save"),
// or when the maker chooses "Start fresh".
const NEW_PRODUCT_DRAFT_KEY = "cliq-admin-new-product-form";

export const productDraftKey = (tenantId: string, userId: string) =>
  `${NEW_PRODUCT_DRAFT_KEY}:${tenantId}:${userId}`;

export function readUnsavedProductDraft<T>(key: string): T | null {
  try {
    // sessionStorage: copies kept before drafts moved to localStorage.
    const raw = localStorage.getItem(key) ?? sessionStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

export function saveUnsavedProductDraft(key: string, draft: unknown) {
  try {
    localStorage.setItem(key, JSON.stringify(draft));
  } catch {
    /* Storage can be unavailable (private mode, full). */
  }
}

export function clearUnsavedProductDraft(tenantId: string, userId: string) {
  const key = productDraftKey(tenantId, userId);
  try {
    localStorage.removeItem(key);
    sessionStorage.removeItem(key);
  } catch {
    /* Storage can be unavailable. */
  }
}

// Sizes typed for a product that was saved without them (left half-filled, or the
// connection dropped): its form shows them again.
const sizesKey = (productId: string) => `cliq-admin-product-sizes:${productId}`;
export const readUnsavedSizes = (productId: string) => readUnsavedProductDraft<SizesState>(sizesKey(productId));
export const saveUnsavedSizes = (productId: string, sizes: SizesState) => saveUnsavedProductDraft(sizesKey(productId), sizes);
export function clearUnsavedSizes(productId: string) {
  try {
    localStorage.removeItem(sizesKey(productId));
  } catch {
    /* Storage can be unavailable. */
  }
}
