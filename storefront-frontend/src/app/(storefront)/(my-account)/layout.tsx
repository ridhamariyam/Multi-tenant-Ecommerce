import type { Metadata } from 'next';
import { notFound } from 'next/navigation';
import type { ReactNode } from 'react';

import { NO_INDEX } from '@/lib/seo';
import { getBrand } from '@/lib/storefront/brand';

/** Personal pages: never indexed, whatever the page itself sets. */
export const metadata: Metadata = { title: 'My Account', robots: NO_INDEX };

/** Basic stores take guest orders only: no account pages. */
export default async function PrivateLayout({ children }: { children: ReactNode }) {
  const brand = await getBrand();
  if (brand && !brand.customerAccounts) notFound();
  return children;
}
