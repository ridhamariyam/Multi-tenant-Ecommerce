import { catalogueApi } from '@/lib/api/catalogue';
import { categorySlug } from '@/lib/catalogue/slug';
import type { ProductSummaryStorefront } from '@/types/catalogue';

export interface StreetCategoryTile {
  id: string;
  name: string;
  href: string;
  /** The category's first product image, or null when it has none yet. */
  imageUrl: string | null;
  imageAlt: string;
}

export interface StreetPriceBand {
  label: string;
  href: string;
  count: number;
}

export interface StreetHomeData {
  categories: StreetCategoryTile[];
  newest: ProductSummaryStorefront[];
  /** Featured products, or (with none featured) the catalogue's first page. */
  featured: ProductSummaryStorefront[];
  /** Up to 8 products for the "Trending Now" grid. */
  trending: ProductSummaryStorefront[];
  /** Price buttons, only for bands that actually hold products. */
  priceBands: StreetPriceBand[];
}

/** Upper bounds (in the store currency) of the "Shop by Price" buttons. */
const PRICE_LIMITS = [1000, 2000, 3000, 5000];

function priceBands(products: ProductSummaryStorefront[]): StreetPriceBand[] {
  const prices = products.map(product => Number(product.price_from)).filter(price => Number.isFinite(price) && price > 0);
  if (prices.length === 0) return [];
  const bands: StreetPriceBand[] = PRICE_LIMITS.map(limit => ({
    label: `Under ₹${limit.toLocaleString('en-IN')}`,
    href: `/products?max_price=${limit}`,
    count: prices.filter(price => price < limit).length,
  }));
  const top = PRICE_LIMITS[PRICE_LIMITS.length - 1];
  bands.push({
    label: `₹${top.toLocaleString('en-IN')} & above`,
    href: `/products?min_price=${top}`,
    count: prices.filter(price => price >= top).length,
  });
  // Drop empty bands and bands that hold exactly what the previous one did.
  return bands.filter((band, i) => band.count > 0 && (i === 0 || band.count !== bands[i - 1].count || i === bands.length - 1));
}

const CATEGORY_LIMIT = 10;

/**
 * What the street home needs beyond GET /storefront/home: top-level
 * categories (each pictured by one of its products) and the newest
 * products. Every request is cached like the rest of the catalogue, and any
 * failure leaves that section out rather than failing the page.
 */
export async function loadStreetHome(): Promise<StreetHomeData> {
  const [categoriesPage, newestPage, featuredPage, allPage] = await Promise.all([
    catalogueApi.listCategories({ page_size: 100 }).catch(() => null),
    catalogueApi.listProducts({ sort: 'newest', page_size: 12 }).catch(() => null),
    catalogueApi.listProducts({ featured: true, page_size: 12 }).catch(() => null),
    catalogueApi.listProducts({ page_size: 100 }).catch(() => null),
  ]);
  const all = allPage?.items ?? [];
  const featured = featuredPage?.items.length ? featuredPage.items : all.slice(0, 12);

  const topLevel = (categoriesPage?.items ?? []).filter(item => !item.parent_id).slice(0, CATEGORY_LIMIT);
  const categories = await Promise.all(
    topLevel.map(async (category): Promise<StreetCategoryTile | null> => {
      const products = await catalogueApi
        .listProducts({ category_id: category.id, page_size: 4 })
        .catch(() => null);
      if (!products || products.items.length === 0) return null;
      const pictured = products.items.find(product => product.primary_image) ?? null;
      return {
        id: category.id,
        name: category.name,
        href: `/collections/${encodeURIComponent(categorySlug(category.name))}`,
        imageUrl: pictured?.primary_image?.url ?? null,
        imageAlt: pictured?.primary_image?.alt_text ?? category.name,
      };
    }),
  );

  return {
    categories: categories.filter((tile): tile is StreetCategoryTile => tile !== null),
    newest: newestPage?.items ?? [],
    featured,
    trending: all.filter(product => product.in_stock).slice(0, 8),
    priceBands: priceBands(all),
  };
}
