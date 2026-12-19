import Link from 'next/link';

import { siteLinks } from '@/components/ecommee/site/data';
import { DmsToOrders, KeralaPalm } from '@/components/ecommee/site/Illustrations';
import { pageMeta } from '@/components/ecommee/site/meta';
import { FinalCta, PageHead } from '@/components/ecommee/site/Parts';
import s from '@/components/ecommee/site/site.module.css';

export const metadata = pageMeta({
  title: 'About Ecommee: online stores made in Kerala',
  description:
    'Ecommee is a Kerala team that builds online stores for small businesses selling on Instagram and WhatsApp: boutiques, modest wear, bridal and kids’ clothing.',
  path: '/about',
  card: 'about',
});

export default async function AboutPage() {
  const { demoUrl } = await siteLinks();
  return (
    <>
      <PageHead
        title="We help small shops sell online, properly"
        lead="Ecommee is a small team in Kerala. We build and look after online stores for businesses that sell on Instagram and WhatsApp."
        path="/about"
        crumb="About"
      />
      <section className={s.section} aria-labelledby="why" style={{ paddingTop: 40 }}>
        <div className={`${s.shell} ${s.grid2}`} style={{ alignItems: 'center' }}>
          <div className={s.prose}>
            <h2 id="why" style={{ marginTop: 0 }}>
              Why we started
            </h2>
            <p>
              Many good boutiques run their whole business in DMs: “price pls”, screenshots of the UPI payment, sizes typed
              in chat and orders kept in a notebook. It works, until it gets busy and orders go missing.
            </p>
            <p>
              A store of their own fixes that, but most website projects are slow, expensive and end the day they are
              delivered. We wanted something simpler: a ready-made store, built for you, with payments, cash on delivery
              and an order dashboard, for a small monthly fee.
            </p>
          </div>
          <DmsToOrders className={s.illus} title="Chat messages turning into a tidy list of orders" />
        </div>
      </section>
      <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="promise">
        <div className={s.shell}>
          <h2 id="promise" className={s.h2}>
            The Ecommee promise
          </h2>
          <ul className={s.grid3} style={{ listStyle: 'none', padding: 0, marginTop: 32 }}>
            <li className={s.card}>
              <h3>A quality store on every plan</h3>
              <p>Basic included. Matched to your brand, never a bare template.</p>
            </li>
            <li className={s.card}>
              <h3>Your month starts when your store does</h3>
              <p>You pay the setup fee and first month to start, but the month only begins the day your store goes live.</p>
            </li>
            <li className={s.card}>
              <h3>Real help on WhatsApp</h3>
              <p>Priority support on every plan, from the people who built your store.</p>
            </li>
          </ul>
        </div>
      </section>
      <section className={s.section} aria-labelledby="where">
        <div className={`${s.shell} ${s.grid2}`} style={{ alignItems: 'center' }}>
          <KeralaPalm className={s.illus} />
          <div className={s.prose}>
            <h2 id="where" style={{ marginTop: 0 }}>
              Based in Kerala
            </h2>
            <p>
              We work with businesses across Kerala and India. We are happy to talk in Malayalam or English, on WhatsApp or
              on a call.
            </p>
            <p>
              <Link href="/contact">Contact us</Link> or <Link href="/how-it-works">see how it works</Link>.
            </p>
          </div>
        </div>
      </section>
      <FinalCta demoUrl={demoUrl} />
    </>
  );
}
