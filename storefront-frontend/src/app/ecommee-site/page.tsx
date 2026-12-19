import Link from 'next/link';

import { FAQ } from '@/components/ecommee/faq';
import { referralsOn, siteLinks } from '@/components/ecommee/site/data';
import { Icon, type IconName } from '@/components/ecommee/site/icons';
import { DashboardSketch, PayOptions, TwoShops, WhatsAppOrder } from '@/components/ecommee/site/Illustrations';
import { pageMeta } from '@/components/ecommee/site/meta';
import { Faq, FinalCta, MainActions, Phone, Tick } from '@/components/ecommee/site/Parts';
import { PlanTeaser, softwareJsonLd } from '@/components/ecommee/site/Plans';
import s from '@/components/ecommee/site/site.module.css';
import { customPlan, listPlans } from '@/lib/api/plans';
import { JsonLd } from '@/lib/seo';

export const metadata = pageMeta({
  title: 'Ecommee: your own online store from ₹699 a month',
  description:
    'An online store for Kerala businesses that sell on Instagram and WhatsApp. UPI, cards and cash on delivery, no commission. We build it for you.',
  path: '/',
  card: 'home',
});

const PROMISE: { icon: IconName; title: string; text: string }[] = [
  { icon: 'store', title: 'A quality store matched to your brand', text: 'Your logo, colours and banners, set up by us. Your product photos improved where they need it.' },
  { icon: 'support', title: 'Priority support on WhatsApp', text: 'Every plan, Basic included. Message us and a real person on the team answers.' },
  { icon: 'percent', title: 'No commission on your sales', text: 'You pay only the plan. Razorpay charges its own fee on online payments, and that is all.' },
];

const STEPS = [
  { title: 'See the demo', text: 'Look around a working store and its dashboard.' },
  { title: 'Pay the setup fee', text: '₹500 on Basic. Send your logo, photos and prices.' },
  { title: 'We build it in 7 days', text: 'Matched to your brand, with your products in.' },
  { title: 'You review it', text: 'See the whole store working. One free round of changes.' },
  { title: 'Go live in 24 hours', text: 'Pay the first month and start sharing your link.' },
];

export default async function EcommeeHomePage() {
  const [{ demoUrl }, plans, referrals, custom] = await Promise.all([siteLinks(), listPlans(), referralsOn(), customPlan()]);
  const short = FAQ.slice(0, 4);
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
            <MainActions demoUrl={demoUrl} />
            <p className={s.proof}>
              <Tick />
              Your first month starts the day your store goes live, not the day you pay.
            </p>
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

      {/* --------------------------------------------------------- promise */}
      <section className={s.section} aria-labelledby="promise">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="promise" className={s.h2}>
              Every plan includes
            </h2>
            <p className={s.lead}>
              Made for small businesses in Kerala that sell on Instagram and WhatsApp: boutiques, modest wear and hijab
              shops, bridal wear and kids’ clothing.
            </p>
          </div>
          <ul className={s.promise} role="list">
            {PROMISE.map(item => (
              <li key={item.title} className={s.promiseItem}>
                <span className={s.glyph} aria-hidden="true">
                  <Icon name={item.icon} />
                </span>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* ---------------------------------------------------- how it works */}
      <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="how">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="how" className={s.h2}>
              From your first message to a live store in about 8 days
            </h2>
            <p className={s.lead}>
              You only pay the setup fee before you see your store.{' '}
              <Link href="/how-it-works" className={s.textLink}>
                Read every step and what it costs
              </Link>
            </p>
          </div>
          <ol className={`${s.steps} ${s.stepsRow}`}>
            {STEPS.map(step => (
              <li key={step.title} className={s.step}>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* -------------------------------------------------------- features */}
      <section className={s.section} aria-labelledby="features">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="features" className={s.h2}>
              Everything you need to sell, nothing you have to set up
            </h2>
            <p className={s.lead}>
              The phone screens are from our demo store.{' '}
              <Link href="/features" className={s.textLink}>
                See every feature by plan
              </Link>
            </p>
          </div>
          <div className={s.featureRows}>
            <article className={s.featureRow}>
              <div>
                <h3>A store that looks good on every phone</h3>
                <p>Most of your customers come from Instagram and WhatsApp on their phones. Your store opens fast there, with your colours and your banners.</p>
                <ul className={s.checks}>
                  <li>Your store at yourbrand.ecommee.online</li>
                  <li>Sizes, stock and photos for every product</li>
                  <li>Guest checkout: no sign-up for your buyers</li>
                </ul>
              </div>
              <div className={s.featureMedia}>
                <Phone name="demo-product" alt="A product page in the Ecommee demo store: a striped shirt, ₹2,190" width={390} height={844} />
              </div>
            </article>
            <article className={s.featureRow}>
              <div>
                <h3>Every order in one dashboard</h3>
                <p>No more scrolling chats to find who paid. Orders, payments, stock and your sales are in one place, on your phone or laptop.</p>
                <ul className={s.checks}>
                  <li>New orders with the size, address and payment</li>
                  <li>Your sales at a glance</li>
                  <li>Add, edit and remove products any time</li>
                </ul>
              </div>
              <div className={s.featureMedia}>
                <DashboardSketch className={s.illus} title="Illustration: a list of orders in the dashboard" />
              </div>
            </article>
            <article className={s.featureRow}>
              <div>
                <h3>“Order on WhatsApp” for buyers who like to chat</h3>
                <p>Some customers still want to ask first. One tap sends you their product and size on WhatsApp, so the chat starts with the order, not “price pls”.</p>
              </div>
              <div className={s.featureMedia}>
                <WhatsAppOrder className={s.illus} title="Illustration: the Order on WhatsApp button opening a chat with the product and size" />
              </div>
            </article>
            <article className={s.featureRow}>
              <div>
                <h3>UPI, cards and cash on delivery</h3>
                <p>Online payments go through your own Razorpay account, straight to your bank. Switch cash on delivery on with your own delivery charges.</p>
                <ul className={s.checks}>
                  <li>UPI, cards and net banking with Razorpay</li>
                  <li>Cash on delivery, on your terms</li>
                  <li>We connect Razorpay for you</li>
                </ul>
              </div>
              <div className={s.featureMedia}>
                <PayOptions className={s.illus} title="Illustration: choosing UPI, card or cash on delivery at checkout" />
              </div>
            </article>
          </div>
        </div>
      </section>

      {/* ---------------------------------------------------------- plans */}
      <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="plans">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="plans" className={s.h2}>
              Basic puts you online. Pro brings you customers.
            </h2>
            <p className={s.lead}>
              Start with Basic if you are new to selling online. If Instagram is already your main shop, Pro pays for
              itself with one or two extra orders a month.
            </p>
          </div>
          <PlanTeaser plans={plans} custom={custom} />
          <p style={{ marginTop: 24 }}>
            <Link href="/pricing" className={s.textLink}>
              Compare plans, setup fees and yearly prices
            </Link>
          </p>
        </div>
      </section>

      {/* ---------------------------------------- refer (only when it is on) */}
      {referrals && (
        <section className={s.section} aria-labelledby="refer">
          <div className={`${s.shell} ${s.grid2}`} style={{ alignItems: 'center' }}>
            <div>
              <h2 id="refer" className={s.h2}>
                Know a business that should be online?
              </h2>
              <p className={s.lead}>Invite a business to Ecommee. When they go live, your next month is free.</p>
              <p style={{ marginTop: 18 }}>
                <Link href="/refer" className={s.textLink}>
                  How Refer &amp; earn works
                </Link>
              </p>
            </div>
            <TwoShops className={s.illus} />
          </div>
        </section>
      )}

      {/* ------------------------------------------------------------ FAQ */}
      <section className={s.section} aria-labelledby="faq">
        <div className={s.shell}>
          <div className={s.sectionHead}>
            <h2 id="faq" className={s.h2}>
              Questions people ask us
            </h2>
          </div>
          <Faq items={short} />
          <p style={{ marginTop: 24 }}>
            <Link href="/pricing#questions" className={s.textLink}>
              More questions and answers
            </Link>
          </p>
        </div>
      </section>

      <FinalCta demoUrl={demoUrl} />
    </>
  );
}
