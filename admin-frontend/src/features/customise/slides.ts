import type { BannerItem } from "../../types/cms";

/** Where a banner goes when tapped. Paths match the storefront's routes. */
export type LinkKind = "none" | "category" | "product" | "custom";

/** The storefront's category address: /collections/<name as a slug> (lib/catalogue/slug.ts there). */
export function categorySlug(name: string): string {
  return name
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

export const categoryLink = (name: string) => `/collections/${categorySlug(name)}`;
export const productLink = (slug: string) => `/products/${slug}`;

/** Which kind of link a saved banner has, so the picker can show it again. */
export function linkKind(link: string | null): LinkKind {
  if (!link) return "none";
  if (link.startsWith("/collections/")) return "category";
  if (link.startsWith("/products/")) return "product";
  return "custom";
}

/** Move a slide up (-1) or down (+1); out-of-range moves change nothing. */
export function move<T>(list: T[], index: number, by: -1 | 1): T[] {
  const to = index + by;
  if (to < 0 || to >= list.length) return list;
  const next = [...list];
  [next[index], next[to]] = [next[to], next[index]];
  return next;
}

export const EMPTY_SLIDE: BannerItem = {
  image_url: null,
  mobile_image_url: null,
  heading: null,
  text: null,
  link_url: null,
  cta_label: null,
  alt_text: null,
};

/** Slides ready to save: blanks become null, slides without a picture are dropped. */
export function slidesToSave(slides: BannerItem[]): BannerItem[] {
  return slides
    .map((s) => Object.fromEntries(Object.entries(s).map(([k, v]) => [k, typeof v === "string" && v.trim() ? v.trim() : null])) as unknown as BannerItem)
    .filter((s) => s.image_url);
}
