import { cache } from 'react';

import { catalogueApi } from '@/lib/api/catalogue';
import { categorySlug } from '@/lib/catalogue/slug';
import type { NavCategory } from '@/context/BrandContext';

/** How many top-level categories the street header lists before "Shop All". */
const NAV_LIMIT = 8;

/**
 * The store's top-level categories as header links, one request per render.
 * Never throws: navigation is optional chrome, the page still works without it.
 */
export const getNavCategories = cache(async (): Promise<NavCategory[]> => {
  try {
    const page = await catalogueApi.listCategories({ page_size: 100 });
    return page.items
      .filter(item => !item.parent_id)
      .slice(0, NAV_LIMIT)
      .map(item => ({ name: item.name, href: `/collections/${encodeURIComponent(categorySlug(item.name))}` }));
  } catch {
    return [];
  }
});
