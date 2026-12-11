import { notFound } from 'next/navigation';
import type { ReactNode } from 'react';

import { getBrand } from '@/lib/storefront/brand';

/** The wishlist needs a signed-in shopper: Basic stores (guest orders only) have none. */
export default async function WishlistLayout({ children }: { children: ReactNode }) {
  const brand = await getBrand();
  if (brand && !brand.customerAccounts) notFound();
  return children;
}
