import Link from 'next/link';

import { LegalPage } from '@/components/ecommee/site/Legal';
import { pageMeta } from '@/components/ecommee/site/meta';
import { Unsure } from '@/components/ecommee/site/Parts';
import { legalEntity } from '@/components/ecommee/site/site';

export const metadata = pageMeta({
  title: 'Terms of service | Ecommee',
  description: 'The terms for using Ecommee online stores: plans, setup fee, payments, your responsibilities and ours, cancellation and changes.',
  path: '/terms',
  card: 'legal',
});

export default function TermsPage() {
  const { city } = legalEntity();
  return (
    <LegalPage title="Terms of service" path="/terms" crumb="Terms of service">
      <p>These terms apply when you use ecommee.online or an Ecommee online store for your business (“you”). By paying a setup fee or a plan you agree to them.</p>

      <h2>1. What Ecommee is</h2>
      <p>
        Ecommee gives businesses their own online store for a monthly or yearly fee: the store, an order dashboard, payments set-up and hosting. We set the
        store up for you; after it goes live, you run it yourself (products, orders, customers).
      </p>

      <h2>2. Plans and fees</h2>
      <ul>
        <li>Each plan has a one-time setup fee and a monthly or yearly price, shown on our <Link href="/pricing">pricing page</Link>. Prices are in Indian rupees.</li>
        <li>The setup fee is paid at sign-up, together with the first month (or year), and is not refundable.</li>
        <li>Only the first month&apos;s plan payment (or first year&apos;s) can be refunded, if you ask by the end of the day after your store goes live. Nothing else is refundable.</li>
        <li>If you use your own domain, you buy it in your own name and pay the domain company for it, including renewals. Connecting it is paid once on Basic and is free on Pro.</li>
        <li>Extras and templates are optional. Extras are billed with your plan (one on Basic, any number on Pro); a template is paid once.</li>
        <li>The first month (or year) is paid at sign-up, together with the setup fee. It starts on the day your store goes live, not on the day you pay. After that, plans are paid in advance, every month or every year.</li>
        <li>If a payment is missed, we remind you by email. If it is still unpaid 7 days after the due date, your store is paused until you pay. Nothing is deleted while it is paused.</li>
        <li>Ecommee takes no commission on your sales. Razorpay charges its own fees on online payments, and your own domain has its own yearly cost, paid by you.</li>
        <li>Custom projects: what you pay before work starts, and what is due before the project goes live, is agreed in a written scope.</li>
        <li>We may change our prices. New clients pay the price shown on the day they sign up. Existing clients get at least 30 days’ notice; the new price applies from their next payment after that.</li>
        <li><Unsure>Prices are shown without GST. If GST applies, it is added to the invoice.</Unsure></li>
      </ul>

      <h2>3. Setup and changes</h2>
      <ul>
        <li>Setup takes 7 days on Basic and Pro from when we have everything we need from you (logo, photos, product details).</li>
        <li>Free revisions during setup: one round on Basic, two on Pro and Custom. Further changes are quoted before we make them and paid before work starts.</li>
        <li>Each plan includes only the features listed for it. Extras can be added for the price shown. Anything else is a Custom project.</li>
      </ul>

      <h2>4. Your responsibilities</h2>
      <ul>
        <li>You are the seller in every sale made through your store. You are responsible for your products, prices, delivery, returns, customer service and the taxes on your sales.</li>
        <li>You must have the right to use the logos, photos and text you give us or upload.</li>
        <li>You must not sell anything illegal, counterfeit or prohibited by Razorpay, or use the store to mislead customers.</li>
        <li>You keep your dashboard password safe and are responsible for what is done with your account.</li>
        <li>Your Razorpay account is between you and Razorpay, under Razorpay’s own terms.</li>
      </ul>

      <h2>5. What we do</h2>
      <ul>
        <li>We build your store as described for your plan, host it and keep it running, and give you priority support on WhatsApp.</li>
        <li><Unsure>We aim to keep stores online at all times but cannot promise they will never be unavailable, for example during maintenance or outages at our providers.</Unsure></li>
      </ul>

      <h2>6. Ownership</h2>
      <p>
        Your content (logo, photos, product details, customer and order data) stays yours. The Ecommee platform, templates and software stay ours; your plan
        lets you use them while it is active.
      </p>

      <h2>7. Cancelling</h2>
      <p>
        You can cancel any time from Plan &amp; billing in your dashboard; your store stays open until the end of the period you have paid for. See our{' '}
        <Link href="/refund-policy">Refund and cancellation policy</Link>. We may suspend or close a store that breaks these terms or is not paid for.
      </p>

      <h2>8. Liability</h2>
      <p>
        <Unsure>
          To the extent the law allows, we are not responsible for indirect losses such as lost sales or profits, and our total liability to you is limited to
          the fees you paid us in the three months before the claim.
        </Unsure>
      </p>

      <h2>9. Law</h2>
      <p>
        These terms are governed by the laws of India.{city ? ` Disputes go to the courts of ${city}, Kerala.` : ''}
      </p>

      <h2>10. Changes to these terms</h2>
      <p>If we change these terms we will update the date at the top and tell our customers about important changes by email or WhatsApp.</p>
    </LegalPage>
  );
}
