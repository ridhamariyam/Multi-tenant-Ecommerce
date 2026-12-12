import Link from 'next/link';

import type { PublicPlan } from '@/lib/api/plans';
import type { PlatformHome } from '@/lib/storefront/brand';

import { rupees, SALES_PHONE_LABEL, SALES_TEL, SALES_WHATSAPP, yearlyLine } from './contact';
import styles from './Ecommee.module.css';

/**
 * What a Basic store has, as the API builds it: none of these are plan
 * features, so every plan (Basic included) gets them.
 */
const BASIC_HAS = [
  { title: 'Your own online store', text: 'At yourbrand.ecommee.online, on the Classic template, with your logo, colours, banners and announcement bar. Fast on any phone.' },
  { title: 'Online payments', text: 'UPI, cards and net banking through your own Razorpay account, paid straight to your bank.' },
  { title: 'Cash on delivery', text: 'Switch COD on with your own rules, and set your delivery charges and free-delivery amount.' },
  { title: 'Easy checkout', text: 'Shoppers buy as a guest in a few taps, with no sign-up, and track their order by its number.' },
  { title: 'One console for everything', text: 'Products with sizes and stock, categories, orders, customers, coupons and reviews, on your phone or laptop.' },
  { title: 'Invoices and your pages', text: 'An invoice for every order, plus your own About, FAQ, privacy, terms and shipping pages, and a WhatsApp button.' },
];

const STEPS = [
  { title: 'Try it', text: 'Type your store name, colours, banners and products and see your store on Basic. Free, nothing to install.' },
  { title: 'Buy Basic', text: 'Create your account and your store. It opens at yourbrand.ecommee.online.' },
  { title: 'Add your products', text: 'Upload your products, connect Razorpay, switch on cash on delivery, set delivery charges.' },
  { title: 'Start selling', text: 'Share your store link on Instagram and WhatsApp. Orders arrive in your console.' },
];

/** Feature keys from the plans API, in the words a store owner uses. */
const FEATURE_LABELS: Record<string, string> = {
  customer_accounts: 'Shopper accounts, wishlist and reviews',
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
  ai_chat: 'AI shopping assistant',
  first_month_refund: '7-day money-back on your first month',
  theme_advanced_sections: 'Video and size-chart sections',
  theme_custom_css: 'Custom CSS',
  priority_support: 'Priority support',
};

const count = (value: number | null, one: string, many: string) =>
  value === null ? `Unlimited ${many}` : `${value.toLocaleString('en-IN')} ${value === 1 ? one : many}`;

/** Basic's limits exactly as the API enforces them. */
function basicLimits(plan: PublicPlan): string[] {
  return [
    `Up to ${count(plan.product_limit, 'product', 'products')}`,
    count(plan.staff_limit, 'login', 'logins'),
    plan.monthly_order_limit === null ? 'Any number of orders' : `Made for about ${plan.monthly_order_limit.toLocaleString('en-IN')} orders a month (never refused)`,
    'Your store at yourbrand.ecommee.online',
    'The Classic template',
  ];
}

/** What a plan adds over the one before it, from the API's feature flags. */
function added(plan: PublicPlan, previous: PublicPlan): string[] {
  return Object.keys(FEATURE_LABELS).filter(key => plan.features[key] && !previous.features[key]).map(key => FEATURE_LABELS[key]);
}

/** The templates on offer. Basic draws Classic; Pro chooses any. */
const TEMPLATES = [
  {
    key: 'classic',
    name: 'Classic',
    text: 'Full-width banner, category cards and product carousels, with your colours on the header and footer. The Basic plan’s template.',
    plan: 'Basic and Pro',
  },
  {
    key: 'pulse',
    name: 'Pulse',
    text: 'Bold and product-led: a short banner, category chips and product rails first, in white, ink and electric blue.',
    plan: 'Pro',
  },
];

export default function EcommeeHome({ home, plans }: Readonly<{ home: PlatformHome; plans: PublicPlan[] }>) {
  const basic = plans.find(p => p.code === 'BASIC') ?? null;
  const upper = plans.filter(p => p.code !== 'BASIC');
  // Only plans the API lists are on sale; while that is Basic alone, nothing here mentions the others.
  const othersOnSale = upper.length > 0;
  const missing = basic && othersOnSale ? Object.keys(FEATURE_LABELS).filter(key => !basic.features[key]).map(key => FEATURE_LABELS[key]) : [];
  const templates = othersOnSale ? TEMPLATES : TEMPLATES.filter(t => t.key === 'classic').map(t => ({ ...t, plan: 'Basic' }));
  return (
    <main>
      <section className={styles.hero}>
        <div className={styles.heroText}>
          <p className={styles.kicker}>Online stores for brands in India</p>
          <h1>Your own online store, ready to sell.</h1>
          <p className={styles.lead}>
            Ecommee gives fashion and lifestyle brands their own website with online payments, cash on delivery,
            invoices and a simple console for orders. No coding, no marketplace commissions.
            {basic && ` Basic starts at ${rupees(basic.monthly_price)} a month.`}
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
          <h2>What you get on Basic</h2>
          <p className={styles.sectionLead}>
            Everything below is in Basic. The demo store is a real Basic store: what you see there is what you get.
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
                Basic stores use Classic, in your own colours. Pro stores can choose any template and change it any time.
                For Pro templates, call <a href={SALES_TEL}>{SALES_PHONE_LABEL}</a>.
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
                    <a href={SALES_TEL} className={styles.templateLink}>
                      Call {SALES_PHONE_LABEL} for details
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
              Prices are being updated. Call <a href={SALES_TEL}>{SALES_PHONE_LABEL}</a> and we will tell you right away.
            </p>
          ) : (
            <ul className={styles.plans}>
              <li className={`${styles.plan} ${styles.planFeatured}`}>
                <span className={styles.badge}>Buy online</span>
                <h3>{basic.name}</h3>
                <p className={styles.price}>
                  {rupees(basic.monthly_price)}
                  <small> / month</small>
                </p>
                <p className={styles.yearly}>
                  {yearlyLine(basic)}
                  {basic.setup_fee > 0 && `${rupees(basic.setup_fee)} one-time setup.`}
                </p>
                <ul className={styles.planLines}>
                  {basicLimits(basic).map(line => (
                    <li key={line}>{line}</li>
                  ))}
                  <li>Online payments and cash on delivery</li>
                  <li>Orders, products, stock and coupons</li>
                </ul>
                {missing.length > 0 && (
                  <details className={styles.notIncluded}>
                    <summary>Not in Basic</summary>
                    <p>{missing.join(', ')}.</p>
                  </details>
                )}
                <div className={styles.planActions}>
                  <a href={home.signupUrl} className={styles.cta}>
                    Buy Basic
                  </a>
                  <Link href="/try" className={styles.ghostDark}>
                    Try it first
                  </Link>
                </div>
              </li>
              {upper.map((plan, i) => (
                <li key={plan.code} className={styles.plan}>
                  <h3>{plan.name}</h3>
                  <p className={styles.price}>
                    {rupees(plan.monthly_price)}
                    <small> / month</small>
                  </p>
                  <p className={styles.yearly}>
                    {yearlyLine(plan)}
                    {plan.setup_fee > 0 && `${rupees(plan.setup_fee)} one-time setup.`}
                  </p>
                  <ul className={styles.planLines}>
                    <li className={styles.planPlus}>Everything in {(i === 0 ? basic : upper[i - 1]).name}, plus:</li>
                    {[
                      `Up to ${count(plan.product_limit, 'product', 'products')}`,
                      count(plan.staff_limit, 'login', 'logins'),
                      ...added(plan, i === 0 ? basic : upper[i - 1]),
                    ].map(line => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                  <div className={styles.planActions}>
                    <a href={SALES_TEL} className={styles.ghostDark}>
                      Call {SALES_PHONE_LABEL}
                    </a>
                    <a href={SALES_WHATSAPP} target="_blank" rel="noreferrer" className={styles.textLink}>
                      or WhatsApp us
                    </a>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {basic && (
            <p className={styles.sectionLead}>
              Refer a brand, get a month free: share your link from Plan &amp; billing in your console. When the brand
              you refer pays for a plan, your next month is on us. No limit.
            </p>
          )}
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
                Questions? Call <a href={SALES_TEL}>{SALES_PHONE_LABEL}</a>.
              </span>
            </li>
          </ul>
        </div>
      </section>

      <section className={styles.final}>
        <div className={styles.inner}>
          <h2>Ready to open your store?</h2>
          <p>See your own store on Basic in a minute, then buy it when you like it.</p>
          <div className={styles.heroActions}>
            <Link href="/try" className={styles.ctaLight}>
              Try Basic with your store
            </Link>
            <a href={home.signupUrl} className={styles.ghost}>
              Buy Basic
            </a>
          </div>
        </div>
      </section>
    </main>
  );
}
