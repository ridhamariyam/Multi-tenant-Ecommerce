import type { CustomStart, PublicPlan } from '@/lib/api/plans';

import { rupees } from '../contact';
import { CUSTOM_FALLBACK, startingPayment } from '../plans';
import Pricing from '../Pricing';
import { SITE_URL } from './site';
import s from './site.module.css';

const byCode = (plans: PublicPlan[], code: string) => plans.find(p => p.code === code) ?? null;

/** The three plans in a line each (home page). Prices come from the API. */
export function PlanTeaser({ plans, custom = CUSTOM_FALLBACK }: Readonly<{ plans: PublicPlan[]; custom?: CustomStart }>) {
  const basic = byCode(plans, 'BASIC');
  const pro = byCode(plans, 'PRO');
  return (
    <ul className={s.teaser} role="list">
      {basic && (
        <li className={s.teaserCard}>
          <h3>Basic</h3>
          <p className={s.teaserPrice}>
            {rupees(basic.monthly_price)}
            <small> a month</small>
          </p>
          <p>Your store online, with payments, cash on delivery, coupons and your order dashboard. {rupees(basic.setup_fee)} one-time setup, {rupees(startingPayment(basic))} to start.</p>
        </li>
      )}
      {pro && (
        <li className={`${s.teaserCard} ${s.teaserPro}`}>
          <h3>Pro</h3>
          <p className={s.teaserPrice}>
            {rupees(pro.monthly_price)}
            <small> a month</small>
          </p>
          <p>Everything in Basic, plus your own domain, the template gallery, abandoned carts and customer accounts. {rupees(pro.setup_fee)} one-time setup, {rupees(startingPayment(pro))} to start.</p>
        </li>
      )}
      <li className={s.teaserCard}>
        <h3>Custom</h3>
        <p className={s.teaserPrice}>
          from {rupees(custom.monthly_price)}<small> a month</small>
        </p>
        <p>Your own design and concept, built to your brief. Setup from {rupees(custom.setup_fee)}.</p>
      </li>
    </ul>
  );
}

/** The plan cards with the monthly/yearly switch: the shared Pricing component in the website's look. */
export function PlanCards({ plans, signupUrl, custom }: Readonly<{ plans: PublicPlan[]; signupUrl: string; custom?: CustomStart }>) {
  const look = { ...s, cta: s.planCta, ghostDark: s.ghostDark } as Record<string, string>;
  return <Pricing plans={plans} signupUrl={signupUrl} custom={custom} styles={look} />;
}

/** SoftwareApplication with Basic and Pro as offers in INR (monthly price). */
export function softwareJsonLd(plans: PublicPlan[]) {
  const offers = plans
    .filter(p => p.code === 'BASIC' || p.code === 'PRO')
    .map(p => ({
      '@type': 'Offer',
      name: `${p.name} plan`,
      price: (p.monthly_price / 100).toFixed(0),
      priceCurrency: 'INR',
      url: `${SITE_URL}/pricing`,
      priceSpecification: {
        '@type': 'UnitPriceSpecification',
        price: (p.monthly_price / 100).toFixed(0),
        priceCurrency: 'INR',
        unitText: 'MONTH',
        referenceQuantity: { '@type': 'QuantitativeValue', value: 1, unitCode: 'MON' },
      },
    }));
  return {
    '@context': 'https://schema.org',
    '@type': 'SoftwareApplication',
    name: 'Ecommee',
    applicationCategory: 'BusinessApplication',
    operatingSystem: 'Web',
    url: `${SITE_URL}/`,
    description: 'Your own online store with UPI, cards, cash on delivery and an order dashboard, set up for you. No commission on sales.',
    publisher: { '@id': `${SITE_URL}/#organization` },
    offers,
  };
}
