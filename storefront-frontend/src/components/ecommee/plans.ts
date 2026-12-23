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
      'Our Default design, matched to your brand colours and theme',
      'Your own domain',
      `${count(plan.staff_limit, 'staff logins')}`,
      'Abandoned carts with a one-tap WhatsApp message',
      'Coupons and discount codes',
      'Customer accounts with Google or email sign-in',
      'Bulk product upload from Excel',
      'Daily summary of your orders and sales by email',
      '7 days setup, 2 free revisions',
    ];
  }
  return [
    `Up to ${count(plan.product_limit, 'products')}, 3 photos each`,
    `Up to ${count(plan.monthly_order_limit, 'orders')} a month`,
    'Our Default design, matched to your brand colours and theme',
    'Your store at yourbrand.ecommee.online',
    `${plan.staff_limit === 1 ? '1 staff login' : count(plan.staff_limit, 'staff logins')}`,
    'Online payments with your own Razorpay, and cash on delivery',
    'Guest checkout',
    'Order dashboard with your sales',
    'Coupons and discount codes',
    'Bulk product upload from Excel',
    'Priority support on WhatsApp',
    '7 days setup, 1 free revision',
  ];
}

/** The smallest Custom size on sale, or null while Custom shows its older starting price. */
export const smallestCustom = (custom: CustomStart) => custom.sizes?.[0] ?? null;

export function customLines(custom: CustomStart): string[] {
  const small = smallestCustom(custom);
  if (small) {
    return [
      'Anything we have to build for you: a page, a tool, or a whole system',
      'Beside your Basic or Pro store, or as software on its own',
      'Your own design and concept',
      'We write down what is included and the price before you pay',
      `With a plan, from ${rupees(small.plan_monthly)} a month. On its own, from ${rupees(small.software_monthly)} a month`,
      'Setup time agreed per project, 2 free revisions',
    ];
  }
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

/** Announced for Pro, not working yet. The API says which are still to come (siteOffers().soon). */
export const SOON_LINE = 'Included in Pro at no extra cost when it launches.';
const SOON: Record<string, { title: string; text: string }> = {
  whatsapp_api: { title: 'WhatsApp messages', text: 'Order updates, cash on delivery confirmation, cart reminders and offers, sent to your shoppers for you.' },
  assistant: { title: 'Quick answers', text: 'Ask about your sales, orders and stock in plain words.' },
};
export const soonItems = (keys: string[]) => keys.flatMap(key => (SOON[key] ? [{ key, ...SOON[key] }] : []));

/** "Why choose Pro", from the plans document. */
export const WHY_PRO = [
  { title: 'You win back lost sales', text: 'See who added a dress to the cart and left, and message them on WhatsApp in one tap.' },
  { title: 'You look like a big brand', text: 'Your own domain, connected free, and no Ecommee branding.' },
  { title: 'You keep your regulars', text: 'Customer accounts let repeat buyers sign in and find their orders.' },
  { title: 'Your team can help', text: '2 staff logins, so a second person can handle orders with their own login.' },
  { title: 'You never outgrow it', text: '1,000 products and 1,000 orders a month, so a big sale day never stops you.' },
];
