import Link from 'next/link';

import { siteLinks } from '@/components/ecommee/site/data';
import { pageMeta } from '@/components/ecommee/site/meta';
import { FinalCta, MainActions, Phone, Tick } from '@/components/ecommee/site/Parts';
import { PlanTeaser, softwareJsonLd } from '@/components/ecommee/site/Plans';
import s from '@/components/ecommee/site/site.module.css';
import { rupees } from '@/components/ecommee/contact';
import { startAction } from '@/components/ecommee/start';
import { customPlan, listPlans, siteOffers } from '@/lib/api/plans';
import { JsonLd } from '@/lib/seo';

export const metadata = pageMeta({
  title: 'Ecommee: your own online store from ₹699 a month',
  description:
    'An online store for Kerala businesses that sell on Instagram and WhatsApp. UPI, cards and cash on delivery, no commission. We build it for you.',
  path: '/',
  card: 'home',
});

const PROOF = [
  'No commission on your sales',
  'Priority support on WhatsApp, Basic included',
  'Your first month starts the day your store goes live',
];

export default async function EcommeeHomePage() {
  const [{ demoUrl, signupUrl }, plans, custom, { addons }] = await Promise.all([siteLinks(), listPlans(), customPlan(), siteOffers()]);
  const template = addons.find(a => a.key === 'classic');
  const extra = addons.find(a => a.key === 'extra');
  const basic = startAction(signupUrl, 'Start with Basic plan', { plan: 'Basic' });
  return (
    <>
      <JsonLd data={softwareJsonLd(plans)} />

      {/* ------------------------------------------------------------ hero */}
      <section className={s.hero} aria-labelledby="hero-title">
        <div className={s.heroGrid}>
          <div>
            <h1 id="hero-title" className={s.h1}>
              Your own online store from ₹699 a month.
            </h1>
            <p className={s.heroPain}>
              <strong>Stop taking orders in DMs.</strong> Shoppers pick a size, pay by UPI, card or cash on delivery,
              and the order lands in your dashboard. We build the store for you.
            </p>
            <MainActions demoUrl={demoUrl} basic={basic} />
            <ul className={s.proofList} role="list">
              {PROOF.map(line => (
                <li key={line} className={s.proof}>
                  <Tick />
                  {line}
                </li>
              ))}
            </ul>
          </div>
          <div className={s.heroArt}>
            <div className={s.chat} aria-hidden="true">
              <p className={s.bubble}>
                Check top in M size?<small>Instagram DM</small>
              </p>
              <p className={s.bubble}>
                Price pls 🙏<small>WhatsApp</small>
              </p>
            </div>
            <Phone name="demo-shop" alt="The Ecommee demo store's shop page on a phone: tops and shirts with prices in rupees" width={390} height={844} priority />
            <p className={s.order}>
              <b>New order</b>
              Madder Check Smock Top, M
              <span> ₹1,690, paid by UPI</span>
              <em>Example order in the demo store</em>
            </p>
          </div>
        </div>
        <div className={s.kasavu} aria-hidden="true" />
      </section>

      {/* ---------------------------------------------------------- plans */}
      <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="plans">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="plans" className={s.h2}>
              Basic puts you online. Pro helps you grow.
            </h2>
            <p className={s.lead}>
              Start with Basic if you are new to selling online. If Instagram is already your main shop, Pro pays for
              itself with one or two extra orders a month.
            </p>
          </div>
          <PlanTeaser plans={plans} custom={custom} />
          {template?.once !== undefined && extra?.monthly !== undefined && (
            <p className={s.lead} style={{ marginTop: 24 }}>
              Want more? Other templates start at {rupees(template.once)} once, and extras are {rupees(extra.monthly)} a month each.
            </p>
          )}
          <p className={s.moreLinks}>
            <Link href="/pricing" className={s.textLink}>
              Compare plans and prices
            </Link>
            <Link href="/how-it-works" className={s.textLink}>
              How it works
            </Link>
            <Link href="/features" className={s.textLink}>
              All features
            </Link>
          </p>
        </div>
      </section>

      <FinalCta demoUrl={demoUrl} basic={basic} />
    </>
  );
}
