import Link from 'next/link';

import { rupees } from '@/components/ecommee/contact';
import { smallestCustom, WHY_PRO } from '@/components/ecommee/plans';
import { siteLinks } from '@/components/ecommee/site/data';
import { PRICING_FAQ } from '@/components/ecommee/site/faqs';
import { pageMeta } from '@/components/ecommee/site/meta';
import { Faq, faqJsonLd, FinalCta, PageHead } from '@/components/ecommee/site/Parts';
import { AddOns, CustomSizes, LaunchingSoon, PlanCards, softwareJsonLd } from '@/components/ecommee/site/Plans';
import s from '@/components/ecommee/site/site.module.css';
import { customPlan, listPlans, siteOffers } from '@/lib/api/plans';
import { JsonLd } from '@/lib/seo';

export async function generateMetadata() {
  const small = smallestCustom(await customPlan());
  return pageMeta({
    title: 'Pricing: Basic ₹699, Pro ₹1,499 a month | Ecommee',
    description: `Online store plans for small businesses: Basic ₹699 a month, Pro ₹1,499, Custom from ${small ? `${rupees(small.build)} once` : '₹1,999'}. One-time setup fee, yearly discount, no commission on sales.`,
    path: '/pricing',
    card: 'pricing',
  });
}

export default async function PricingPage() {
  const [{ demoUrl, signupUrl }, plans, custom, { addons, soon }] = await Promise.all([siteLinks(), listPlans(), customPlan(), siteOffers()]);
  const small = smallestCustom(custom);
  const basic = plans.find(p => p.code === 'BASIC');
  const pro = plans.find(p => p.code === 'PRO');
  return (
    <>
      <JsonLd data={[softwareJsonLd(plans), faqJsonLd(PRICING_FAQ)]} />
      <PageHead
        title="Simple plans. No commission on your sales."
        lead="Message us and we’ll send you a private link to start. You pay the one-time setup fee and your first month together. We build your store, and your month starts the day it goes live. Then pay monthly or yearly. That is the whole deal."
        path="/pricing"
        crumb="Pricing"
      />

      <section className={s.section} aria-labelledby="plans-title" style={{ paddingTop: 32 }}>
        <div className={s.shell}>
          <h2 id="plans-title" className={s.srOnly}>
            Plans and prices
          </h2>
          <PlanCards plans={plans} signupUrl={signupUrl} custom={custom} soon={soon} />
        </div>
      </section>

      <AddOns items={addons} />
      <CustomSizes sizes={custom.sizes ?? []} />
      <LaunchingSoon keys={soon} />

      <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="setup">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="setup" className={s.h2}>
              Setup fees and setup time
            </h2>
            <p className={s.lead}>
              The setup fee is paid once, together with your first month (or year), before we start building. The setup fee is
              not refunded. Your month starts the day your store goes live.{' '}
              <Link href="/how-it-works" className={s.textLink}>
                How setup works
              </Link>
            </p>
          </div>
          <div className={s.tableWrap}>
            <table className={s.table}>
              <caption className={s.srOnly}>Setup fee, setup time and free revisions by plan</caption>
              <thead>
                <tr>
                  <th scope="col">Plan</th>
                  <th scope="col">One-time setup fee</th>
                  <th scope="col">Setup time</th>
                  <th scope="col">Free revisions</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">Basic</th>
                  <td>{basic ? rupees(basic.setup_fee) : '₹500'}</td>
                  <td>7 days</td>
                  <td>1 round</td>
                </tr>
                <tr>
                  <th scope="row">Pro</th>
                  <td>{pro ? rupees(pro.setup_fee) : '₹500'}</td>
                  <td>7 days</td>
                  <td>2 rounds</td>
                </tr>
                <tr>
                  <th scope="row">Custom</th>
                  <td>From {rupees(small ? small.build : custom.setup_fee)}</td>
                  <td>Agreed per project</td>
                  <td>2 rounds</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      <section className={s.section} aria-labelledby="why-pro">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="why-pro" className={s.h2}>
              Why choose Pro
            </h2>
            <p className={s.lead}>
              Every plan already gets a quality store and priority support. Pro is about growth: more customers, more
              repeat buyers, more sales.
            </p>
          </div>
          <ol className={s.grid3} style={{ listStyle: 'none', padding: 0 }}>
            {WHY_PRO.map(point => (
              <li key={point.title} className={s.card}>
                <h3>{point.title}</h3>
                <p>{point.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="questions-title" id="questions">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 className={s.h2} id="questions-title">
              Questions about plans and payments
            </h2>
          </div>
          <Faq items={PRICING_FAQ} />
        </div>
      </section>

      <FinalCta demoUrl={demoUrl} />
    </>
  );
}
