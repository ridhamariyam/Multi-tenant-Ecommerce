import { notFound } from 'next/navigation';

import TryBasic from '@/components/ecommee/preview/TryBasic';
import { pageMeta } from '@/components/ecommee/site/meta';
import s from '@/components/ecommee/site/site.module.css';
import { listPlans } from '@/lib/api/plans';
import { getBrand } from '@/lib/storefront/brand';

export const metadata = pageMeta({
  title: 'Try Basic: see your own store | Ecommee',
  description: 'Type your store name, colours, banners and products and see your store on the Ecommee Basic plan, free.',
  path: '/try',
  card: 'home',
});

export const dynamic = 'force-dynamic';

/** The try-it builder, inside the website's own header and footer. */
export default async function TryBasicPage() {
  const brand = await getBrand();
  if (!brand?.platformHome) notFound();
  const basic = (await listPlans()).find(plan => plan.code === 'BASIC') ?? null;
  return (
    <div className={s.tryTheme}>
      <TryBasic home={brand.platformHome} basic={basic} />
    </div>
  );
}
