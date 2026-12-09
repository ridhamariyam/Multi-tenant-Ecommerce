import type { PublicPlan } from '@/lib/api/plans';
import type { PlatformHome } from '@/lib/storefront/brand';

import styles from './Ecommee.module.css';

/** What every store gets, whatever the plan. */
const OFFER = [
  {
    title: 'Your own online store',
    text: 'A fast, mobile-first shop at yourbrand.ecommee.online with your logo, colours, banners and products. Not a marketplace listing: your customers, your brand.',
  },
  {
    title: 'Payments and cash on delivery',
    text: 'Take UPI, cards and net banking through your own Razorpay account, straight to your bank. Offer cash on delivery too, with your own rules.',
  },
  {
    title: 'Orders in one console',
    text: 'Products, stock, orders, customers, coupons and reviews in one place, on your phone or your laptop. Every order gets its invoice.',
  },
  {
    title: 'Easy checkout for shoppers',
    text: 'Shoppers can buy as a guest or with an account, track their order and come back to their wishlist.',
  },
  {
    title: 'Shipping and GST',
    text: 'Book couriers and print labels through Shiprocket, and get GST and cash-on-delivery reports for filing (from Growth).',
  },
  {
    title: 'Grow when you are ready',
    text: 'Your own domain, more store templates, email campaigns, abandoned-cart reminders, team logins and AI product photos come with Growth and Pro.',
  },
];

const STEPS = [
  { title: 'Choose a plan', text: 'Start with a free trial, no card needed, or talk to us and pick the plan that fits.' },
  { title: 'We set up your store', text: 'We create your store with your name, logo and colours, and help you add your first products.' },
  { title: 'Connect payments', text: 'Link your Razorpay account for online payments, switch on cash on delivery, set your delivery charges.' },
  { title: 'Start selling', text: 'Share your store link on Instagram and WhatsApp. Orders arrive in your console.' },
];

/** Feature keys from the plans API, in the words a store owner uses. */
const FEATURE_LABELS: Record<string, string> = {
  custom_domains: 'Your own domain',
  theme_templates_all: 'Every store template',
  theme_editor: 'Theme editor with live preview',
  lookbooks: 'Shoppable lookbooks',
  shiprocket: 'Shiprocket shipping',
  email_campaigns: 'Email campaigns',
  abandoned_cart_emails: 'Abandoned-cart emails',
  review_request_emails: 'Review-request emails',
  phone_otp: 'Phone OTP sign-in',
  sheets_export: 'Google Sheets order export',
  gst_cod_reports: 'GST and COD reports',
  customer_tags: 'Customer tags',
  team_roles: 'Team logins and roles',
  audit_log: 'Activity log',
  ai_studio: 'AI studio',
  theme_advanced_sections: 'Video and size-chart sections',
  theme_custom_css: 'Custom CSS',
  priority_support: 'Priority support',
};

const BASIC_INCLUDES = [
  'Your store at yourbrand.ecommee.online',
  'The Classic store template',
  'Online payments and cash on delivery',
  'Guest checkout and customer accounts',
  'Orders, products, stock and coupons',
  'An invoice for every order',
];

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
const upTo = (value: number | null, noun: string) => (value === null ? `Unlimited ${noun}` : `Up to ${value.toLocaleString('en-IN')} ${noun}`);

function planLines(plan: PublicPlan, previous: PublicPlan | null): string[] {
  const limits = [
    upTo(plan.product_limit, 'products'),
    plan.staff_limit === 1 ? '1 staff login' : upTo(plan.staff_limit, 'staff logins'),
    plan.monthly_order_limit === null ? 'Any number of orders' : `Made for ${plan.monthly_order_limit.toLocaleString('en-IN')} orders a month`,
  ];
  if (!previous) return [...limits, ...BASIC_INCLUDES];
  const added = Object.keys(FEATURE_LABELS).filter(key => plan.features[key] && !previous.features[key]);
  return [...limits, `Everything in ${previous.name}, plus:`, ...added.map(key => FEATURE_LABELS[key])];
}

export default function EcommeeHome({ home, plans }: Readonly<{ home: PlatformHome; plans: PublicPlan[] }>) {
  const setupFee = plans[0]?.setup_fee ?? 0;
  return (
    <main>
      <section className={styles.hero}>
        <div className={styles.heroText}>
          <p className={styles.kicker}>Online stores for brands in India</p>
          <h1>Your own online store, ready to sell.</h1>
          <p className={styles.lead}>
            Ecommee gives fashion and lifestyle brands their own website with online payments, cash on delivery,
            invoices and shipping, all run from one simple console. No coding, no marketplace commissions.
          </p>
          <div className={styles.heroActions}>
            <a href={home.signupUrl} className={styles.cta}>
              Start your free trial
            </a>
            <a href={home.demoUrl} className={styles.ghost}>
              See a demo store
            </a>
          </div>
        </div>
        <a href={home.demoUrl} className={styles.preview} aria-label="Open the demo store">
          <span className={styles.previewBar}>
            <i />
            <i />
            <i />
            <span>{home.demoUrl.replace(/^https?:\/\//, '')}</span>
          </span>
          {/* eslint-disable-next-line @next/next/no-img-element -- a static picture of the demo store */}
          <img src="/images/ecommee/store-preview.jpg" alt="The Ecommee demo store" />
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
            Ecommee is an e-commerce platform for small and growing brands. You get a complete store of your own,
            with your name on it, instead of a listing on someone else&apos;s marketplace. We host it, keep it secure
            and fast, and keep adding to it. You add your products and take the orders.
          </p>
        </div>
      </section>

      <section id="offer" className={styles.section}>
        <div className={styles.inner}>
          <h2>What we offer</h2>
          <ul className={styles.grid}>
            {OFFER.map(item => (
              <li key={item.title} className={styles.card}>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section id="how" className={`${styles.section} ${styles.tint}`}>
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

      <section id="pricing" className={styles.section}>
        <div className={styles.inner}>
          <h2>Pricing</h2>
          <p className={styles.sectionLead}>
            Simple monthly plans. Change or cancel any time.
            {setupFee > 0 && ` A one-time setup fee of ${rupees(setupFee)} with your first payment.`}
          </p>
          {plans.length === 0 ? (
            <p className={styles.sectionLead}>Prices are being updated. Write to us and we will send them right away.</p>
          ) : (
            <ul className={styles.plans}>
              {plans.map((plan, i) => (
                <li key={plan.code} className={`${styles.plan} ${plan.code === 'GROWTH' ? styles.planFeatured : ''}`}>
                  {plan.code === 'GROWTH' && <span className={styles.badge}>Most popular</span>}
                  <h3>{plan.name}</h3>
                  <p className={styles.price}>
                    {rupees(plan.monthly_price)}
                    <small> / month</small>
                  </p>
                  {plan.yearly_price > 0 && <p className={styles.yearly}>or {rupees(plan.yearly_price)} a year</p>}
                  <ul className={styles.planLines}>
                    {planLines(plan, i > 0 ? plans[i - 1] : null).map(line => (
                      <li key={line} className={line.endsWith('plus:') ? styles.planPlus : undefined}>
                        {line}
                      </li>
                    ))}
                  </ul>
                  <a href={home.signupUrl} className={plan.code === 'GROWTH' ? styles.cta : styles.ghostDark}>
                    Start with {plan.name}
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      <section id="about" className={`${styles.section} ${styles.tint}`}>
        <div className={`${styles.inner} ${styles.about}`}>
          <div>
            <h2>About us</h2>
            <p>
              We started Ecommee for the brands we kept meeting: people with great products, selling through Instagram
              DMs and WhatsApp, who wanted a proper store of their own but not the cost and fuss of building one.
            </p>
            <p>
              So we built one platform that does the hard parts well (payments, cash on delivery, invoices, shipping,
              a store that loads fast on any phone) and we set it up with you. You stay in charge of your brand, your
              prices and your customers.
            </p>
          </div>
          <ul className={styles.values}>
            <li>
              <strong>Your brand first</strong>
              <span>Your name, your domain, your customer list. Never ours.</span>
            </li>
            <li>
              <strong>Made for India</strong>
              <span>Rupee pricing, UPI, cash on delivery, GST and Indian couriers built in.</span>
            </li>
            <li>
              <strong>People who help</strong>
              <span>We set your store up with you and are a message away when you need us.</span>
            </li>
          </ul>
        </div>
      </section>

      <section className={styles.final}>
        <div className={styles.inner}>
          <h2>Ready to open your store?</h2>
          <p>Start free today, or open the demo store and click around first.</p>
          <div className={styles.heroActions}>
            <a href={home.signupUrl} className={styles.ctaLight}>
              Start your free trial
            </a>
            <a href={home.demoUrl} className={styles.ghost}>
              See a demo store
            </a>
          </div>
        </div>
      </section>
    </main>
  );
}
