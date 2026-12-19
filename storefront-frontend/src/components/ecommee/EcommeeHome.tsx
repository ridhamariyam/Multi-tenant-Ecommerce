import Link from 'next/link';

import type { PublicPlan } from '@/lib/api/plans';
import type { PlatformHome } from '@/lib/storefront/brand';

import { rupees, SALES_PHONE_LABEL, SALES_TEL, SALES_WHATSAPP } from './contact';
import styles from './Ecommee.module.css';
import { FAQ } from './faq';
import Pricing from './Pricing';

/** What every plan has, Basic included ("Ecommee plans and how it works"). */
const BASIC_HAS = [
  { title: 'A store matched to your brand', text: 'Our template, with banners and sections redesigned in your colours and style. Fast on any phone.' },
  { title: 'Online payments', text: 'UPI, cards and net banking through your own Razorpay account, paid straight to your bank.' },
  { title: 'Cash on delivery', text: 'Your store goes live with cash on delivery, so you can sell from day one.' },
  { title: 'Order on WhatsApp', text: 'An “Order on WhatsApp” button on every product, and guest checkout in a few taps.' },
  { title: 'Your order dashboard', text: 'Orders, sales totals and simple reports. Add, edit and remove products yourself, any time.' },
  { title: 'Priority support', text: 'Help on WhatsApp whenever you need it, on every plan.' },
];

/** How a store gets made, from the plans document. */
const STEPS = [
  { title: 'Register', text: 'Create your account and add your products and details.' },
  { title: 'Choose a plan', text: 'Pay the one-time setup fee. We start building your store, matched to your brand.' },
  { title: 'Review your store', text: 'In 7 days (10 on Pro) you see the complete working store before paying anything more.' },
  { title: 'Go live', text: 'Pay the first month and your store goes live within 24 hours, with cash on delivery and WhatsApp ordering.' },
];

/** The templates on offer. Basic draws Classic; Pro chooses any. */
const TEMPLATES = [
  {
    key: 'classic',
    name: 'Classic',
    text: 'Full-width banner, category cards and product carousels, matched to your brand colours. The Basic plan’s template.',
    plan: 'Basic',
  },
  {
    key: 'pulse',
    name: 'Pulse',
    text: 'Bold and product-led: a short banner, category chips and product rails first, in white, ink and electric blue.',
    plan: 'Pro: template gallery',
  },
];

export default function EcommeeHome({ home, plans }: Readonly<{ home: PlatformHome; plans: PublicPlan[] }>) {
  const basic = plans.find(p => p.code === 'BASIC') ?? null;
  // Pro's gallery shows only once Pro is on sale (listed by the API).
  const othersOnSale = plans.some(p => p.code === 'PRO');
  const templates = othersOnSale ? TEMPLATES : TEMPLATES.filter(t => t.key === 'classic');
  return (
    <main>
      <section className={styles.hero}>
        <div className={styles.heroText}>
          <p className={styles.kicker}>Online stores for brands in India</p>
          <h1>Your own online store, ready to sell.</h1>
          <p className={styles.lead}>
            Ecommee gives small and growing businesses their own online store, set up for you and matched to your
            brand. You see the complete working store before you pay the first month. No commission on your sales.
            {basic && ` From ${rupees(basic.monthly_price)} a month.`}
          </p>
          <div className={styles.heroActions}>
            <Link href="/try" className={styles.cta}>
              Try Basic with your store
            </Link>
            <a href={home.demoUrl} className={styles.ghost}>
              See the Basic demo store
            </a>
          </div>
        </div>
        <a href={home.demoUrl} className={styles.preview} aria-label="Open the Basic demo store">
          <span className={styles.previewBar}>
            <i />
            <i />
            <i />
            <span>{home.demoUrl.replace(/^https?:\/\//, '')}</span>
          </span>
          {/* eslint-disable-next-line @next/next/no-img-element -- a static picture of the demo store */}
          <img src="/images/ecommee/store-preview.jpg" alt="The Ecommee demo store, on the Basic plan" />
          <span className={styles.previewCard}>
            {/* eslint-disable-next-line @next/next/no-img-element -- a static product picture */}
            <img src="/images/ecommee/product-preview.jpg" alt="" />
            <span>
              <strong>New order</strong>
              <small>Cocoa Stripe Shirt · Cash on delivery</small>
            </span>
          </span>
        </a>
      </section>

      <section id="what" className={styles.band}>
        <div className={styles.inner}>
          <h2>What is Ecommee?</h2>
          <p className={styles.bandText}>
            Ecommee is an e-commerce platform for small and growing brands. You get a complete store of your own, with
            your name on it, instead of a listing on someone else&apos;s marketplace. We host it and keep it secure and
            fast. You add your products and take the orders.
          </p>
        </div>
      </section>

      <section id="offer" className={styles.section}>
        <div className={styles.inner}>
          <h2>What every plan gets</h2>
          <p className={styles.sectionLead}>
            Everything below is in Basic and every plan above it. The demo store is a real Basic store.
          </p>
          <ul className={styles.grid}>
            {BASIC_HAS.map(item => (
              <li key={item.title} className={styles.card}>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
              </li>
            ))}
          </ul>
          <div className={styles.offerActions}>
            <Link href="/try" className={styles.cta}>
              Try it with your own store
            </Link>
            <a href={home.demoUrl} className={styles.ghostDark}>
              Open the demo store
            </a>
          </div>
        </div>
      </section>

      <section id="templates" className={`${styles.section} ${styles.tint}`}>
        <div className={styles.inner}>
          <h2>Store templates</h2>
          <p className={styles.sectionLead}>
            {othersOnSale ? (
              <>
                Basic stores use Classic, matched to your brand. Pro stores choose from the template gallery, and we
                adapt it to your brand.
              </>
            ) : (
              'Every store uses Classic, in your own colours.'
            )}
          </p>
          <ul className={styles.templates}>
            {templates.map(t => (
              <li key={t.key} className={styles.template}>
                <div className={`${styles.templateArt} ${t.key === 'classic' ? styles.artClassic : styles.artPulse}`} aria-hidden="true">
                  <span className={styles.artBar} />
                  <span className={styles.artHero} />
                  <span className={styles.artRow}>
                    <i />
                    <i />
                    <i />
                    <i />
                  </span>
                </div>
                <div className={styles.templateBody}>
                  <h3>{t.name}</h3>
                  <p>{t.text}</p>
                  <span className={styles.templatePlan}>{t.plan}</span>
                  {t.key === 'classic' ? (
                    <Link href="/try" className={styles.templateLink}>
                      Preview Classic with your store
                    </Link>
                  ) : (
                    <a href={SALES_WHATSAPP} target="_blank" rel="noreferrer" className={styles.templateLink}>
                      Ask us on WhatsApp
                    </a>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section id="how" className={styles.section}>
        <div className={styles.inner}>
          <h2>How it works</h2>
          <ol className={styles.steps}>
            {STEPS.map((step, i) => (
              <li key={step.title}>
                <span className={styles.stepNumber}>{i + 1}</span>
                <h3>{step.title}</h3>
                <p>{step.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section id="pricing" className={`${styles.section} ${styles.tint}`}>
        <div className={styles.inner}>
          <h2>Pricing</h2>
          {basic === null ? (
            <p className={styles.sectionLead}>
              Prices are being updated. Message us on{' '}
              <a href={SALES_WHATSAPP} target="_blank" rel="noreferrer">
                WhatsApp
              </a>{' '}
              and we will tell you right away.
            </p>
          ) : (
            <Pricing plans={plans} signupUrl={home.signupUrl} />
          )}
        </div>
      </section>

      <section id="faq" className={styles.section}>
        <div className={styles.inner}>
          <h2>Common questions</h2>
          <div className={styles.faq}>
            {FAQ.map(item => (
              <details key={item.q}>
                <summary>{item.q}</summary>
                <p>{item.a}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <section id="about" className={styles.section}>
        <div className={`${styles.inner} ${styles.about}`}>
          <div>
            <h2>About us</h2>
            <p>
              We started Ecommee for the brands we kept meeting: people with great products, selling through Instagram
              DMs and WhatsApp, who wanted a proper store of their own but not the cost and fuss of building one.
            </p>
            <p>
              So we built one platform that does the hard parts well (payments, cash on delivery, invoices, a store that
              loads fast on any phone) and we help you get started. You stay in charge of your brand, your prices and
              your customers.
            </p>
          </div>
          <ul className={styles.values}>
            <li>
              <strong>Your brand first</strong>
              <span>Your name, your store, your customer list. Never ours.</span>
            </li>
            <li>
              <strong>Made for India</strong>
              <span>Rupee pricing, UPI, cash on delivery and GST invoices built in.</span>
            </li>
            <li>
              <strong>People who help</strong>
              <span>
                Questions? Call <a href={SALES_TEL}>{SALES_PHONE_LABEL}</a> or{' '}
                <a href={SALES_WHATSAPP} target="_blank" rel="noreferrer">
                  WhatsApp us
                </a>
                .
              </span>
            </li>
          </ul>
        </div>
      </section>

      <section className={styles.final}>
        <div className={styles.inner}>
          <h2>Ready to open your store?</h2>
          <p>Basic puts you online. Pro brings you customers.</p>
          <div className={styles.heroActions}>
            <Link href="/try" className={styles.ctaLight}>
              Try Basic with your store
            </Link>
            <a href={home.signupUrl} className={styles.ghost}>
              Register your store
            </a>
          </div>
        </div>
      </section>
    </main>
  );
}
