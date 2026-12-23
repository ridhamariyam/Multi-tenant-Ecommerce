import { FAQ } from '../faq';

/** The full FAQ on /pricing: the plans document's questions, then costs and terms in plain words. */
export const PRICING_FAQ: readonly { q: string; a: string }[] = [
  ...FAQ,
  {
    q: 'Is the setup fee refundable?',
    a: 'No. The setup fee pays for building your store, so it is not refunded.',
  },
  {
    q: 'When do I pay the monthly plan?',
    a: 'The first month (or year) is paid at sign-up, together with the setup fee, and it starts the day your store goes live, so the days we spend building it are not charged. After that you pay every month (or once a year) in advance.',
  },
  {
    q: 'What happens if I miss a monthly payment?',
    a: 'Your store is paused until the payment is made. Nothing is deleted, and it opens again once you pay.',
  },
  {
    q: 'How do I cancel?',
    a: 'Log in to your dashboard, open Plan & billing and choose Cancel plan, on Basic or Pro. Your store stays open until the end of what you have paid for, and no more payments are due. Nothing is deleted: pay again any time to reopen it.',
  },
  {
    q: 'How much does it cost to move from Basic to Pro?',
    a: 'Only the Pro plan. There is no setup fee for moving, and the days you haven’t used on Basic are taken off your first Pro payment. Open Plan & billing in your dashboard to move.',
  },
  {
    q: 'Are there any other costs?',
    a: 'Razorpay takes its own fee on each online payment. If you use your own domain, you pay the domain company for it each year. Changes after your free revisions are quoted before we make them.',
  },
];
