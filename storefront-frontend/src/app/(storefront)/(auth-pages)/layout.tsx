import { notFound } from 'next/navigation';
import type { ReactNode } from 'react';

import { getBrand } from '@/lib/storefront/brand';

/** Sign-in pages: Basic stores take guest orders only, so they have none. */
export default async function AuthPagesLayout({ children }: { children: ReactNode }) {
  const brand = await getBrand();
  if (brand && !brand.customerAccounts) notFound();
  return children;
}
