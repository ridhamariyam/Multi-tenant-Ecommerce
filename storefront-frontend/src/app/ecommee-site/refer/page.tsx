import { notFound } from 'next/navigation';

import { referralsOn, siteLinks } from '@/components/ecommee/site/data';
import { TwoShops } from '@/components/ecommee/site/Illustrations';
import { pageMeta } from '@/components/ecommee/site/meta';
import { FinalCta, PageHead, Unsure } from '@/components/ecommee/site/Parts';
import s from '@/components/ecommee/site/site.module.css';

export const metadata = pageMeta({
  title: 'Refer a business to Ecommee',
  description: 'Invite a business to Ecommee. When they go live and pay their first month, your next month is free.',
  path: '/refer',
  card: 'refer',
});

/* Hidden (404, not linked, not in the sitemap) until referral rewards are switched on (FEATURE_REFERRALS). */
export const dynamic = 'force-dynamic';

export default async function ReferPage() {
  if (!(await referralsOn())) notFound();
  const { demoUrl, consoleUrl } = await siteLinks();
  return (
    <>
      <PageHead
        title="Invite a business. Get a month free."
        lead="Invite a business to Ecommee. When they go live, your next month is free."
        path="/refer"
        crumb="Refer & earn"
      />
      <section className={s.section} style={{ paddingTop: 40 }} aria-labelledby="how">
        <div className={`${s.shell} ${s.grid2}`} style={{ alignItems: 'start' }}>
          <div>
            <h2 id="how" className={s.h2} style={{ marginBottom: 28 }}>
              How it works
            </h2>
            <ol className={s.steps}>
              <li className={s.step}>
                <h3>Share your link</h3>
                <p>
                  Find your referral link in your dashboard under Billing (<a href={consoleUrl}>sign in</a>) and send it to a
                  business you know.
                </p>
              </li>
              <li className={s.step}>
                <h3>They set up their store</h3>
                <p>They sign up with your link, pay the setup fee and first month, and we build their store.</p>
              </li>
              <li className={s.step}>
                <h3>They go live and pay their first month</h3>
                <p>Once their store is live and their first month is paid, your reward is added.</p>
              </li>
              <li className={s.step}>
                <h3>Your next month is free</h3>
                <p>Your next renewal is covered. On a yearly plan, your renewal date moves one month later.</p>
              </li>
            </ol>
          </div>
          <TwoShops className={s.illus} />
        </div>
      </section>
      <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="rules">
        <div className={`${s.shell} ${s.prose}`}>
          <h2 id="rules" className={s.h2}>
            The rules, in plain words
          </h2>
          <ul>
            <li>One free month for each business you refer that goes live and pays its first month (monthly or yearly).</li>
            <li>Free months add up: refer three businesses, get three months.</li>
            <li>
              <Unsure>Your own store must be live and paid up to use a free month.</Unsure>
            </li>
            <li>
              <Unsure>The business must be new to Ecommee, and you can’t refer your own store or another store you run.</Unsure>
            </li>
            <li>
              <Unsure>Rewards are never paid out as cash.</Unsure>
            </li>
            <li>
              <Unsure>We may cancel a reward if a referral is not genuine.</Unsure>
            </li>
          </ul>
        </div>
      </section>
      <FinalCta demoUrl={demoUrl} />
    </>
  );
}
