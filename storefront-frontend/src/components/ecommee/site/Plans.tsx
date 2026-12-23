import type { AddOn, CustomSize, CustomStart, PublicPlan } from '@/lib/api/plans';

import { rupees } from '../contact';
import { CUSTOM_FALLBACK, smallestCustom, SOON_LINE, soonItems, startingPayment } from '../plans';
import Pricing from '../Pricing';
import { SITE_URL } from './site';
import s from './site.module.css';

const byCode = (plans: PublicPlan[], code: string) => plans.find(p => p.code === code) ?? null;

/** The three plans in a line each (home page). Prices come from the API. */
export function PlanTeaser({ plans, custom = CUSTOM_FALLBACK }: Readonly<{ plans: PublicPlan[]; custom?: CustomStart }>) {
  const basic = byCode(plans, 'BASIC');
  const pro = byCode(plans, 'PRO');
  const small = smallestCustom(custom);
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
          <p>Everything in Basic, plus your own domain, 2 staff logins, abandoned carts and customer accounts. {rupees(pro.setup_fee)} one-time setup, {rupees(startingPayment(pro))} to start.</p>
        </li>
      )}
      <li className={s.teaserCard}>
        <h3>Custom</h3>
        <p className={s.teaserPrice}>
          from {rupees(small ? small.build : custom.monthly_price)}
          <small>{small ? ' once' : ' a month'}</small>
        </p>
        {small ? (
          <p>Anything we have to build for you. Then from {rupees(small.plan_monthly)} a month with a plan, or from {rupees(small.software_monthly)} on its own.</p>
        ) : (
          <p>Your own design and concept, built to your brief. Setup from {rupees(custom.setup_fee)}.</p>
        )}
      </li>
    </ul>
  );
}

/** Small, Medium and Large. Shown only once they are on sale. */
export function CustomSizes({ sizes }: Readonly<{ sizes: CustomSize[] }>) {
  if (!sizes.length) return null;
  const both = (monthly: number, yearly: number) => (
    <>
      {rupees(monthly)} a month
      <br />
      or {rupees(yearly)} a year
    </>
  );
  return (
    <section className={s.section} aria-labelledby="custom-sizes">
      <div className={s.shell}>
        <div className={s.sectionHead}>
          <h2 id="custom-sizes" className={s.h2}>
            Custom sizes
          </h2>
          <p className={s.lead}>
            If we already have it, it is an extra on your plan. If we have to build it, it is Custom. We tell you the size and write
            down the price before you pay.
          </p>
        </div>
        <div className={s.tableWrap}>
          <table className={s.table}>
            <caption className={s.srOnly}>Custom prices by size</caption>
            <thead>
              <tr>
                <th scope="col">Size</th>
                <th scope="col">Build, once</th>
                <th scope="col">With a plan</th>
                <th scope="col">Software only</th>
              </tr>
            </thead>
            <tbody>
              {sizes.map(size => (
                <tr key={size.key}>
                  <th scope="row">{size.name}</th>
                  <td>
                    {size.starts_from && 'from '}
                    {rupees(size.build)}
                  </td>
                  <td>{both(size.plan_monthly, size.plan_yearly)}</td>
                  <td>{both(size.software_monthly, size.software_yearly)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className={s.lead} style={{ marginTop: 20 }}>“With a plan” is added to your Basic or Pro price. “Software only” is for something without a store.</p>
      </div>
    </section>
  );
}

/** Template levels, own domain and extras. Shown only once they can be bought. */
export function AddOns({ items }: Readonly<{ items: AddOn[] }>) {
  if (!items.length) return null;
  return (
    <section className={`${s.section} ${s.sectionMist}`} aria-labelledby="add-ons">
      <div className={s.shell}>
        <div className={s.sectionHead}>
          <h2 id="add-ons" className={s.h2}>
            Add to your plan
          </h2>
          <p className={s.lead}>Our Default design is included. Everything here is optional.</p>
        </div>
        <ul className={s.grid3} role="list" style={{ listStyle: 'none', padding: 0 }}>
          {items.map(item => (
            <li key={item.key} className={s.card}>
              <h3>{item.key === 'domain' || item.key === 'extra' || item.key === 'pro' ? item.name : `${item.name} template`}</h3>
              <p>
                <strong>
                  {item.once !== undefined ? `${rupees(item.once)} once` : `${rupees(item.monthly ?? 0)} a month or ${rupees(item.yearly ?? 0)} a year`}
                </strong>
              </p>
              <p>{item.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/** What Pro gets soon. Nothing once it is on, or its label is switched off. */
export function LaunchingSoon({ keys }: Readonly<{ keys: string[] }>) {
  const items = soonItems(keys);
  if (!items.length) return null;
  return (
    <section className={s.section} aria-labelledby="launching-soon">
      <div className={s.shell}>
        <div className={s.sectionHead}>
          <h2 id="launching-soon" className={s.h2}>
            Launching soon
          </h2>
          <p className={s.lead}>{SOON_LINE}</p>
        </div>
        <ul className={s.grid2} role="list" style={{ listStyle: 'none', padding: 0, display: 'grid', gap: 20 }}>
          {items.map(item => (
            <li key={item.key} className={s.card}>
              <h3>{item.title}</h3>
              <p>{item.text}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

/** The plan cards with the monthly/yearly switch: the shared Pricing component in the website's look. */
export function PlanCards({ plans, signupUrl, custom, soon }: Readonly<{ plans: PublicPlan[]; signupUrl: string | null; custom?: CustomStart; soon?: string[] }>) {
  const look = { ...s, cta: s.planCta, ghostDark: s.ghostDark } as Record<string, string>;
  return <Pricing plans={plans} signupUrl={signupUrl} custom={custom} soon={soon} styles={look} />;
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
