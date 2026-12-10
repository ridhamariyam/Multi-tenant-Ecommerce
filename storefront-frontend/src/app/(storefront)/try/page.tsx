import type { Metadata } from 'next';
import { notFound } from 'next/navigation';

import TryBasic from '@/components/ecommee/preview/TryBasic';
import { listPlans } from '@/lib/api/plans';
import { getBrand } from '@/lib/storefront/brand';

export const metadata: Metadata = {
  title: { absolute: 'Try Basic: see your own store | Ecommee' },
  description: 'Type your store name, colours, banners and products and see your store on the Ecommee Basic plan, free.',
  alternates: { canonical: '/try' },
};

export const dynamic = 'force-dynamic';

/** Only on the Ecommee website (the platform's root domain); brand stores have no such page. */
export default async function TryBasicPage() {
  const brand = await getBrand();
  if (!brand?.platformHome) notFound();
  const basic = (await listPlans()).find(plan => plan.code === 'BASIC') ?? null;
  return <TryBasic home={brand.platformHome} basic={basic} />;
}
