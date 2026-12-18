import Link from 'next/link';

import { siteLinks } from '@/components/ecommee/site/data';
import { pageMeta } from '@/components/ecommee/site/meta';
import { FinalCta, MainActions, PageHead, Phone } from '@/components/ecommee/site/Parts';
import s from '@/components/ecommee/site/site.module.css';

export const metadata = pageMeta({
  title: 'See a live demo store | Ecommee',
  description:
    'Open a working Ecommee demo store: browse products, pick a size, add to cart. A short tour of what your boutique’s own store can look like.',
  path: '/demo',
  card: 'demo',
});

const TOUR = [
  { shot: 'demo-shop', title: '1. The shop page', text: 'Your products with photos and prices, in a grid your customers can scroll on their phone.', alt: 'The demo store shop page' },
  { shot: 'demo-product', title: '2. A product', text: 'Photos, price and sizes, then “Add to cart”. No account needed to buy.', alt: 'A product page in the demo store: a striped shirt, ₹2,190' },
];

export default async function DemoPage() {
  const { demoUrl } = await siteLinks();
  return (
    <>
      <PageHead
        title="Try a working store before you decide"
        lead="Our demo store is a real Ecommee store with test products. Browse it the way your customers would."
        path="/demo"
        crumb="Demo"
      >
        <div style={{ marginTop: 26 }}>
          <MainActions demoUrl={demoUrl} />
        </div>
      </PageHead>
      <section className={s.section} aria-labelledby="tour">
        <div className={s.shell}>
          <h2 id="tour" className={s.h2} style={{ marginBottom: 32 }}>
            A short tour
          </h2>
          <ol className={s.grid2} style={{ listStyle: 'none', padding: 0, maxWidth: 760 }}>
            {TOUR.map(stop => (
              <li key={stop.shot} style={{ display: 'grid', gap: 18, justifyItems: 'center', textAlign: 'center' }}>
                <Phone name={stop.shot} alt={stop.alt} width={390} height={844} small />
                <div>
                  <h3 style={{ fontSize: 21 }}>{stop.title}</h3>
                  <p style={{ color: '#464e72', marginTop: 6 }}>{stop.text}</p>
                </div>
              </li>
            ))}
          </ol>
          <p className={s.lead} style={{ marginTop: 40 }}>
            At checkout your customers pay by UPI, card or net banking, or choose cash on delivery. The demo uses the
            Basic plan’s template; yours is matched to your brand’s colours, logo and photos.{' '}
            <Link href="/features" className={s.textLink}>
              See everything a store can do
            </Link>
          </p>
        </div>
      </section>
      <FinalCta demoUrl={demoUrl} />
    </>
  );
}
