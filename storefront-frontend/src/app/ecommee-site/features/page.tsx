import Link from 'next/link';

import { siteLinks } from '@/components/ecommee/site/data';
import { Icon, type IconName } from '@/components/ecommee/site/icons';
import { pageMeta } from '@/components/ecommee/site/meta';
import { DashboardSketch, PayOptions, WhatsAppOrder } from '@/components/ecommee/site/Illustrations';
import { FinalCta, PageHead, Phone } from '@/components/ecommee/site/Parts';
import s from '@/components/ecommee/site/site.module.css';

export const metadata = pageMeta({
  title: 'Store features: WhatsApp orders, UPI, COD | Ecommee',
  description:
    'An online store for your clothing shop: WhatsApp orders, UPI, cards, cash on delivery and an order dashboard, plus Pro tools for Instagram and Google.',
  path: '/features',
  card: 'features',
});

type Row = { icon: IconName; title: string; text: string; plans: 'Every plan' | 'Pro and Custom' };

const GROUPS: { id: string; title: string; lead: string; rows: Row[] }[] = [
  {
    id: 'selling',
    title: 'Selling',
    lead: 'A store your Instagram and WhatsApp customers can buy from in a few taps.',
    rows: [
      { icon: 'store', title: 'Your own store, matched to your brand', text: 'Built on our template with your logo, colours, banners and sections. Your product photos cleaned up during setup where they need it.', plans: 'Every plan' },
      { icon: 'phone', title: 'Made for phones', text: 'Fast and easy to use on the phones your customers already shop on.', plans: 'Every plan' },
      { icon: 'whatsapp', title: '“Order on WhatsApp” button', text: 'On every product, for customers who like to chat before they buy.', plans: 'Every plan' },
      { icon: 'bag', title: 'Guest checkout', text: 'Customers buy without creating an account or remembering a password.', plans: 'Every plan' },
      { icon: 'globe', title: 'Your web address', text: 'yourbrand.ecommee.online on Basic, with a small “Powered by Ecommee” in the footer. Your own domain on Pro and Custom, with no Ecommee branding.', plans: 'Every plan' },
    ],
  },
  {
    id: 'payments',
    title: 'Payments',
    lead: 'Get paid the way your customers like to pay. The money goes to you, not through us.',
    rows: [
      { icon: 'card', title: 'UPI, cards and net banking', text: 'Through your own Razorpay account, straight to your bank. We connect it for you.', plans: 'Every plan' },
      { icon: 'cash', title: 'Cash on delivery', text: 'Switch it on with your own delivery charges. Your store can go live with cash on delivery from day one.', plans: 'Every plan' },
      { icon: 'percent', title: 'No commission', text: 'Ecommee takes nothing from your sales. Razorpay charges its own fee on online payments.', plans: 'Every plan' },
    ],
  },
  {
    id: 'dashboard',
    title: 'Your dashboard',
    lead: 'One place for orders, products and how your business is doing.',
    rows: [
      { icon: 'receipt', title: 'Orders in one list', text: 'Every order with the products, sizes, address and how it was paid, with an invoice for each.', plans: 'Every plan' },
      { icon: 'upload', title: 'Products, sizes and stock', text: 'Add, edit and remove products yourself, any time. Up to 50 products with 3 photos each on Basic; 500 with 6 photos on Pro.', plans: 'Every plan' },
      { icon: 'chart', title: 'Your sales', text: 'See what you sold and how the business is doing.', plans: 'Every plan' },
      { icon: 'support', title: 'Priority support on WhatsApp', text: 'Every plan, Basic included.', plans: 'Every plan' },
    ],
  },
  {
    id: 'growth',
    title: 'Pro growth tools',
    lead: 'For businesses where online is already a main sales channel.',
    rows: [
      { icon: 'globe', title: 'Instagram and Google selling', text: 'A product feed you connect to your Instagram shop and Google Merchant Center, so your products can appear on Instagram and Google Shopping.', plans: 'Pro and Custom' },
      { icon: 'bag', title: 'Abandoned carts', text: 'A list of customers who left items in their cart, with a one-tap WhatsApp button to follow up yourself.', plans: 'Pro and Custom' },
      { icon: 'chart', title: 'Ads tracking', text: 'Meta Pixel and Google Analytics, for anyone running Instagram or Google ads.', plans: 'Pro and Custom' },
      { icon: 'tag', title: 'Coupons and discount codes', text: 'For festival offers like Eid, Onam, Vishu and Christmas.', plans: 'Pro and Custom' },
      { icon: 'users', title: 'Customer accounts', text: 'Repeat buyers sign in with Google or email and find their orders.', plans: 'Pro and Custom' },
      { icon: 'upload', title: 'Bulk upload from Excel', text: 'Add many products at once from a spreadsheet.', plans: 'Pro and Custom' },
      { icon: 'store', title: 'Template gallery and 2 staff logins', text: 'Choose your design from the gallery, adapted to your brand, and give a second person access.', plans: 'Pro and Custom' },
    ],
  },
];

export default async function FeaturesPage() {
  const { demoUrl } = await siteLinks();
  return (
    <>
      <PageHead
        title="Everything your clothing shop needs to sell online"
        lead="Every plan gets a complete store with payments, cash on delivery and an order dashboard. Pro adds tools that bring you more customers."
        path="/features"
        crumb="Features"
      >
        <nav aria-label="On this page" style={{ marginTop: 22 }}>
          <ul className={s.actions} style={{ listStyle: 'none', padding: 0 }}>
            {GROUPS.map(g => (
              <li key={g.id}>
                <a href={`#${g.id}`} className={s.textLink}>
                  {g.title}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </PageHead>

      {GROUPS.map((group, i) => (
        <section key={group.id} id={group.id} className={`${s.section} ${i % 2 ? s.sectionMist : ''}`} aria-labelledby={`${group.id}-title`}>
          <div className={s.shell}>
            <div className={s.featureRow} style={{ alignItems: 'start' }}>
              <div>
                <h2 id={`${group.id}-title`} className={s.h2}>
                  {group.title}
                </h2>
                <p className={s.lead}>{group.lead}</p>
                <ul className={s.promise} role="list" style={{ marginTop: 28, gridTemplateColumns: '1fr' }}>
                  {group.rows.map(row => (
                    <li key={row.title} className={s.promiseItem} style={{ gridTemplateColumns: 'auto 1fr' }}>
                      <span className={s.glyph} aria-hidden="true" style={{ gridRow: 'span 3', marginBottom: 0 }}>
                        <Icon name={row.icon} />
                      </span>
                      <h3>{row.title}</h3>
                      <p style={{ gridColumn: 2 }}>{row.text}</p>
                      <p style={{ gridColumn: 2, fontSize: 14, fontWeight: 700, color: row.plans === 'Every plan' ? '#167A42' : '#001462' }}>{row.plans}</p>
                    </li>
                  ))}
                </ul>
              </div>
              <div className={s.featureMedia} style={{ position: 'sticky', top: 110 }}>
                {group.id === 'selling' && <Phone name="demo-shop" alt="The demo store's shop page on a phone" width={390} height={844} />}
                {group.id === 'payments' && <PayOptions className={s.illus} title="Illustration: choosing UPI, card or cash on delivery at checkout" />}
                {group.id === 'dashboard' && <DashboardSketch className={s.illus} title="Illustration: a list of orders in the dashboard" />}
                {group.id === 'growth' && <WhatsAppOrder className={s.illus} title="Illustration: a one-tap WhatsApp message to a customer" />}
              </div>
            </div>
          </div>
        </section>
      ))}

      <section className={s.section} aria-labelledby="compare">
        <div className={s.shell}>
          <h2 id="compare" className={s.h2}>
            Not sure which plan?
          </h2>
          <p className={s.lead}>
            Start with Basic if you are just starting to sell online; you can move to Pro any time.{' '}
            <Link href="/pricing" className={s.textLink}>
              Compare the plans
            </Link>
          </p>
        </div>
      </section>
      <FinalCta demoUrl={demoUrl} />
    </>
  );
}
