'use client';

import { useState } from 'react';

import type { CustomStart, PublicPlan } from '@/lib/api/plans';

import { freeLabel, rupees, SALES_WHATSAPP } from './contact';
import { CUSTOM_FALLBACK, customLines, planLines as lines, startingPayment } from './plans';
import defaultStyles from './Ecommee.module.css';

/**
 * The three plans from "Ecommee plans and how it works": Basic and Pro with
 * the prices the API sells at, and Custom, which is quoted per client.
 */

export default function Pricing({
  plans,
  signupUrl,
  styles = defaultStyles,
  custom = CUSTOM_FALLBACK,
}: Readonly<{
  plans: PublicPlan[];
  signupUrl: string;
  /** Custom's starting prices (customPlan()). */
  custom?: CustomStart;
  /** The look: the class names this component uses. */
  styles?: Record<string, string>;
}>) {
  const [yearly, setYearly] = useState(false);
  const onSale = plans.filter(p => p.code === 'BASIC' || p.code === 'PRO');
  // "1 month free" on yearly.
  const free = onSale.length ? freeLabel(onSale[0]) : '';

  return (
    <>
      <p className={styles.sectionLead}>
        <strong>Basic puts you online. Pro brings you customers.</strong> No commission on your sales: you pay only the
        plan. Razorpay charges its own fee on online payments.
      </p>

      <div className={styles.billingToggle} role="group" aria-label="Billing period">
        <button type="button" aria-pressed={!yearly} onClick={() => setYearly(false)}>
          Monthly
        </button>
        <button type="button" aria-pressed={yearly} onClick={() => setYearly(true)}>
          Yearly {free && <small>{free}</small>}
        </button>
      </div>

      <ul className={styles.plans}>
        {onSale.map(plan => (
          <li key={plan.code} className={`${styles.plan} ${plan.code === 'PRO' ? styles.planFeatured : ''}`}>
            {plan.code === 'PRO' && <span className={styles.badge}>Brings you customers</span>}
            <h3>{plan.name}</h3>
            <p className={styles.price}>
              {rupees(yearly ? plan.yearly_price : plan.monthly_price)}
              <small>{yearly ? ' / year' : ' / month'}</small>
            </p>
            <p className={styles.yearly}>
              {yearly
                ? `${rupees(plan.monthly_price)} a month if paid monthly. `
                : `or ${rupees(plan.yearly_price)} a year${freeLabel(plan) ? ` (${freeLabel(plan)})` : ''}. `}
              {plan.setup_fee > 0 &&
                `${rupees(plan.setup_fee)} one-time setup fee (non-refundable). To start: ${rupees(startingPayment(plan))}, the setup fee and your first month.`}
            </p>
            <ul className={styles.planLines}>
              {lines(plan).map(line => (
                <li key={line}>{line}</li>
              ))}
            </ul>
            <div className={styles.planActions}>
              <a href={signupUrl} className={plan.code === 'PRO' ? styles.cta : styles.ghostDark}>
                Start with {plan.name}
              </a>
            </div>
          </li>
        ))}
        <li className={styles.plan}>
          <h3>Custom</h3>
          <p className={styles.price}>
            from {yearly ? 'a quote' : rupees(custom.monthly_price)}
            {!yearly && <small> / month</small>}
          </p>
          <p className={styles.yearly}>
            {yearly ? 'Yearly price quoted for your project. ' : ''}Plus a one-time setup from {rupees(custom.setup_fee)}.
          </p>
          <ul className={styles.planLines}>
            {customLines(custom).map(line => (
              <li key={line}>{line}</li>
            ))}
          </ul>
          <div className={styles.planActions}>
            <a href={SALES_WHATSAPP} target="_blank" rel="noreferrer" className={styles.ghostDark}>
              Talk to us on WhatsApp
            </a>
          </div>
        </li>
      </ul>
    </>
  );
}
