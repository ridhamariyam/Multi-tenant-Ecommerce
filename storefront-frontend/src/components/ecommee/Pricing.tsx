'use client';

import { useState } from 'react';

import type { CustomStart, PublicPlan } from '@/lib/api/plans';

import { rupees, savingLabel, SALES_WHATSAPP } from './contact';
import { CUSTOM_FALLBACK, customLines, planLines as lines, smallestCustom, SOON_LINE, soonItems, startingPayment } from './plans';
import { startAction } from './start';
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
  soon = [],
}: Readonly<{
  plans: PublicPlan[];
  /** null while sign-up is closed: the buttons open WhatsApp. */
  signupUrl: string | null;
  /** Custom's starting prices (customPlan()). */
  custom?: CustomStart;
  /** Announced for Pro (siteOffers().soon). */
  soon?: string[];
  /** The look: the class names this component uses. */
  styles?: Record<string, string>;
}>) {
  const [yearly, setYearly] = useState(false);
  const small = smallestCustom(custom);
  const onSale = plans.filter(p => p.code === 'BASIC' || p.code === 'PRO');

  return (
    <>
      <p className={styles.sectionLead}>
        <strong>Basic puts you online. Pro helps you grow.</strong> No commission on your sales: you pay only the
        plan. Razorpay charges its own fee on online payments.
      </p>

      <div className={styles.billingToggle} role="group" aria-label="Billing period">
        <button type="button" aria-pressed={!yearly} onClick={() => setYearly(false)}>
          Monthly
        </button>
        <button type="button" aria-pressed={yearly} onClick={() => setYearly(true)}>
          Yearly
        </button>
      </div>

      <ul className={styles.plans}>
        {onSale.map(plan => (
          <li key={plan.code} className={`${styles.plan} ${plan.code === 'PRO' ? styles.planFeatured : ''}`}>
            {plan.code === 'PRO' && <span className={styles.badge}>Helps you grow</span>}
            <h3>{plan.name}</h3>
            <p className={styles.price}>
              {rupees(yearly ? plan.yearly_price : plan.monthly_price)}
              <small>{yearly ? ' / year' : ' / month'}</small>
            </p>
            <p className={styles.yearly}>
              {yearly
                ? `${savingLabel(plan) ? `${savingLabel(plan)}. ` : ''}${rupees(plan.monthly_price)} a month if paid monthly. `
                : `or ${rupees(plan.yearly_price)} a year${savingLabel(plan) ? ` (${savingLabel(plan)})` : ''}. `}
              {plan.setup_fee > 0 &&
                `${rupees(plan.setup_fee)} one-time setup fee (non-refundable). To start: ${rupees(startingPayment(plan, yearly))}, the setup fee and your first ${yearly ? 'year' : 'month'}.`}
            </p>
            <ul className={styles.planLines}>
              {lines(plan).map(line => (
                <li key={line}>{line}</li>
              ))}
            </ul>
            {plan.code === 'PRO' && soonItems(soon).length > 0 && (
              <p className={styles.yearly}>
                <strong>Launching soon:</strong> {soonItems(soon).map(x => x.title).join(' and ')}. {SOON_LINE}
              </p>
            )}
            <div className={styles.planActions}>
              <StartButton signupUrl={signupUrl} plan={plan.name} className={plan.code === 'PRO' ? styles.cta : styles.ghostDark} />
            </div>
          </li>
        ))}
        <li className={styles.plan}>
          <h3>Custom</h3>
          {small ? (
            <>
              <p className={styles.price}>
                from {rupees(small.build)}
                <small> once</small>
              </p>
              <p className={styles.yearly}>
                To build it, then from {rupees(yearly ? small.plan_yearly : small.plan_monthly)} a {yearly ? 'year' : 'month'} with a plan.{' '}
                <a href="#custom-sizes">See the sizes</a>
              </p>
            </>
          ) : (
            <>
              <p className={styles.price}>
                from {yearly ? 'a quote' : rupees(custom.monthly_price)}
                {!yearly && <small> / month</small>}
              </p>
              <p className={styles.yearly}>
                {yearly ? 'Yearly price quoted for your project. ' : ''}Plus a one-time setup from {rupees(custom.setup_fee)}.
              </p>
            </>
          )}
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

function StartButton({ signupUrl, plan, className }: Readonly<{ signupUrl: string | null; plan: string; className: string }>) {
  const start = startAction(signupUrl, `Start with ${plan}`, { plan });
  return (
    <a {...start.link} className={className}>
      {start.label}
    </a>
  );
}
