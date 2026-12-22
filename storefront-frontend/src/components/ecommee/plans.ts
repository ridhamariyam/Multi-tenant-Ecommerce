// Plain data, not a client module: server pages and the client pricing toggle both read it.
import type { CustomStart, PublicPlan } from '@/lib/api/plans';

import { rupees } from './contact';

const count = (value: number | null, many: string) =>
  value === null ? `Unlimited ${many}` : `${value.toLocaleString('en-IN')} ${many}`;

/** What each plan's card lists, in the plans document's words. */
export function planLines(plan: PublicPlan): string[] {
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
      '7 days setup, 2 free revisions',
    ];
  }
  return [
    `Up to ${count(plan.product_limit, 'products')}, 3 photos each`,
    `Up to ${count(plan.monthly_order_limit, 'orders')} a month`,
    '1 template, matched to your brand colours and theme',
    'Your store at yourbrand.ecommee.online',
    `${plan.staff_limit === 1 ? '1 staff login' : count(plan.staff_limit, 'staff logins')}`,
    'Online payments with your own Razorpay, and cash on delivery',
    'Guest checkout',
    'Order dashboard with your sales',
    'Bulk product upload from Excel',
    'Priority support on WhatsApp',
    '7 days setup, 1 free revision',
  ];
}

export function customLines(custom: CustomStart): string[] {
  return [
    'Everything in Pro',
    'Your own design and concept',
    'Products, photos, orders and staff logins agreed per project',
    'Your own domain',
    'Setup time agreed per project, 2 free revisions',
    `Setup from ${rupees(custom.setup_fee)}, paid with the first month (${rupees(custom.setup_fee + custom.monthly_price)} to start)`,
  ];
}

/** Custom's seeded starting prices, for when the API can't be reached. */
export const CUSTOM_FALLBACK: CustomStart = { monthly_price: 199900, setup_fee: 999900 };

/** What a new client pays at sign-up: the setup fee and the first month (or year) together. */
export const startingPayment = (plan: { setup_fee: number; monthly_price: number; yearly_price?: number }, yearly = false) =>
  plan.setup_fee + (yearly && plan.yearly_price ? plan.yearly_price : plan.monthly_price);

/** "Why choose Pro", from the plans document. */
export const WHY_PRO = [
  { title: 'Customers find you on Instagram and Google', text: 'A product feed you connect to your Instagram shop and Google Merchant Center, so your products can show up on Instagram and Google Shopping.' },
  { title: 'You win back lost sales', text: 'See who added a dress to the cart and left, and message them on WhatsApp in one tap.' },
  { title: 'See how your ads do', text: 'Meta Pixel and Google Analytics receive product views, add-to-carts, checkouts and purchases from your store, for your ad reports.' },
  { title: 'You look like a big brand', text: 'Your own domain, your own design from the gallery, and no Ecommee branding.' },
  { title: 'You run offers and keep regulars', text: 'Coupon codes for festival sales like Eid, Onam, Vishu and Christmas, and customer accounts for repeat buyers.' },
  { title: 'You never outgrow it', text: '1,000 products and 1,000 orders a month, so a big sale day never stops you.' },
];
