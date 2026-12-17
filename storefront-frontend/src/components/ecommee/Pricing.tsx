'use client';

import { useState } from 'react';

import type { PublicPlan } from '@/lib/api/plans';

import { freeLabel, rupees, SALES_WHATSAPP } from './contact';
import styles from './Ecommee.module.css';

/**
 * The three plans from "Ecomme plans and how it works": Basic and Pro with
 * the prices the API sells at, and Custom, which is quoted per client.
 */

const count = (value: number | null, many: string) =>
  value === null ? `Unlimited ${many}` : `${value.toLocaleString('en-IN')} ${many}`;

/** What each plan's card lists, in the document's words. */
function lines(plan: PublicPlan): string[] {
  if (plan.code === 'PRO') {
    return [
      `Up to ${count(plan.product_limit, 'products')}, 6 photos each`,
      `Up to ${count(plan.monthly_order_limit, 'orders')} a month`,
      'Choose from the template gallery, matched to your brand',
      'Your own domain',
      `${count(plan.staff_limit, 'staff logins')}`,
      'Meta Pixel and Google Analytics for your ads',
      'Abandoned carts with a one-tap WhatsApp message',
      'Product feed for Instagram and Google Shopping',
      'Coupons and discount codes',
      'Customer accounts with Google or email sign-in',
      'Bulk product upload from Excel',
      '10 days setup, 2 free revisions',
    ];
  }
  return [
    `Up to ${count(plan.product_limit, 'products')}, 3 photos each`,
    `Up to ${count(plan.monthly_order_limit, 'orders')} a month`,
    '1 template, matched to your brand colours and theme',
    'Your store at yourbrand.ecommee.online',
    `${plan.staff_limit === 1 ? '1 staff login' : count(plan.staff_limit, 'staff logins')}`,
    'Online payments with your own Razorpay, and cash on delivery',
    '“Order on WhatsApp” button and guest checkout',
    'Order dashboard with your sales',
    'Priority support on WhatsApp',
    '7 days setup, 1 free revision',
  ];
}

const CUSTOM_LINES = [
  'Everything in Pro',
  'Your own design and concept',
  'Products, photos, orders and staff logins agreed per project',
  'Your own domain',
  'Setup time agreed per project, 2 free revisions',
  'Build from ₹14,999: half before work starts, half before going live',
];

export default function Pricing({ plans, signupUrl }: Readonly<{ plans: PublicPlan[]; signupUrl: string }>) {
  const [yearly, setYearly] = useState(false);
  const onSale = plans.filter(p => p.code === 'BASIC' || p.code === 'PRO');
  // "2 months free till 31 Dec" during the New Year offer, "1 month free" after it.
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
              {plan.setup_fee > 0 && `${rupees(plan.setup_fee)} one-time setup fee (non-refundable).`}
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
            from {yearly ? 'a quote' : '₹1,999'}
            {!yearly && <small> / month</small>}
          </p>
          <p className={styles.yearly}>
            {yearly ? 'Yearly price quoted for your project. ' : ''}Plus a one-time build from ₹14,999.
          </p>
          <ul className={styles.planLines}>
            {CUSTOM_LINES.map(line => (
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

/** "Common client questions", word for word from the plans document. */
export const FAQ = [
  {
    q: 'Do I pay before I see the store?',
    a: 'Only the setup fee. You see the full working store before paying the first month.',
  },
  {
    q: 'Do you take a cut of my sales?',
    a: 'No. You pay only the plan. Razorpay charges its own fee on online payments.',
  },
  {
    q: 'Can I add products myself?',
    a: 'Yes. You add, edit and remove products from your dashboard any time.',
  },
  {
    q: 'What if my product photos aren’t good?',
    a: 'We improve them during setup where we can.',
  },
  {
    q: 'Can I start with Basic and move to Pro later?',
    a: 'Yes, you can upgrade any time.',
  },
  {
    q: 'Can I use my own website name?',
    a: 'Yes, on Pro and Custom. You pay for the domain and we set it up.',
  },
  {
    q: 'What if I need changes after the store is live?',
    a: 'Small changes are charged per request. Anything bigger becomes a Custom project.',
  },
  {
    q: 'Do I need online payments from day one?',
    a: 'No. Your store goes live with cash on delivery and WhatsApp ordering, and you connect Razorpay when you’re ready.',
  },
];
