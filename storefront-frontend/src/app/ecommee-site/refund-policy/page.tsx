import Link from 'next/link';

import { LegalPage } from '@/components/ecommee/site/Legal';
import { pageMeta } from '@/components/ecommee/site/meta';
import { Unsure } from '@/components/ecommee/site/Parts';
import { TEAM_EMAIL, WHATSAPP_LABEL } from '@/components/ecommee/site/site';

export const metadata = pageMeta({
  title: 'Refund and cancellation policy | Ecommee',
  description: 'Ecommee refunds and cancellation: the setup fee is non-refundable, plans are paid in advance, and how to cancel your plan from your dashboard.',
  path: '/refund-policy',
  card: 'legal',
});

export default function RefundPage() {
  return (
    <LegalPage title="Refund and cancellation policy" path="/refund-policy" crumb="Refund and cancellation">
      <p>This policy covers payments made to Ecommee for setup fees and plans.</p>

      <h2>Setup fee</h2>
      <p>The setup fee pays for building your store and is not refundable, including if you decide not to continue after the review.</p>

      <h2>Monthly and yearly plans</h2>
      <ul>
        <li>Plans are paid in advance: monthly plans every month, yearly plans once a year.</li>
        <li>The first month is paid at sign-up with the setup fee, and starts the day your store goes live.</li>
        <li>
          <Unsure>If you decide not to go ahead before your store goes live, your first month has not started: tell us and we refund it. The setup fee is not refunded.</Unsure>
        </li>
        <li>
          <Unsure>Payments for a period that has started are not refunded, and we do not refund part of a month or the unused months of a yearly plan.</Unsure>
        </li>
      </ul>

      <h2>Custom projects</h2>
      <p>
        <Unsure>The setup fee is not refunded once work has started. The first month is treated as for Basic and Pro.</Unsure>
      </p>

      <h2>How to cancel</h2>
      <ol>
        <li>
          Log in to your dashboard, open <strong>Plan &amp; billing</strong> and choose <strong>Cancel plan</strong>. This works for Basic and Pro. You can
          also message us on WhatsApp {WHATSAPP_LABEL} or email <a href={`mailto:${TEAM_EMAIL}`}>{TEAM_EMAIL}</a> from your registered number or email.
        </li>
        <li>Your store stays open until the end of the period you have paid for, and no more payments are due.</li>
        <li>Changed your mind? Choose <strong>Keep my plan</strong> in Plan &amp; billing before that date.</li>
        <li>
          <Unsure>After that it is closed. Ask us before then if you want a copy of your products and orders.</Unsure>
        </li>
      </ol>

      <h2>Payments made by mistake</h2>
      <p>
        If you are charged twice or charged the wrong amount, tell us and we will refund the extra to the original payment method.{' '}
        <Unsure>Refunds are started within 2 working days and usually reach you in 5–7 working days, depending on your bank.</Unsure>
      </p>

      <h2>Buying from a store that runs on Ecommee?</h2>
      <p>
        Ecommee does not sell the products in the stores we host. For returns, refunds or delivery questions about an order, contact the store you bought from;
        each store has its own policy. See also our <Link href="/terms">Terms of service</Link>.
      </p>
    </LegalPage>
  );
}
