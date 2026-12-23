import Link from 'next/link';

import { LegalPage } from '@/components/ecommee/site/Legal';
import { pageMeta } from '@/components/ecommee/site/meta';
import { Unsure } from '@/components/ecommee/site/Parts';
import { TEAM_EMAIL, WHATSAPP_LABEL } from '@/components/ecommee/site/site';

export const metadata = pageMeta({
  title: 'Refund and cancellation policy | Ecommee',
  description: 'Ecommee refunds and cancellation: the first month can be refunded until the day after your store goes live, nothing else is refundable, and how to cancel your plan from your dashboard.',
  path: '/refund-policy',
  card: 'legal',
});

export default function RefundPage() {
  return (
    <LegalPage title="Refund and cancellation policy" path="/refund-policy" crumb="Refund and cancellation">
      <p>This policy covers payments made to Ecommee: setup fees, plans, templates, extras and Custom projects.</p>

      <h2>What we refund</h2>
      <p>
        Only your first month&apos;s plan payment (or first year&apos;s, if you pay yearly). Ask us by the end of the day after your store goes live and we
        refund it. After that, there are no refunds.
      </p>

      <h2>What we do not refund</h2>
      <ul>
        <li>The one-time setup fee. It pays for building your store.</li>
        <li>Templates, extras and connecting your own domain. The domain itself is bought from the domain company, under its own rules.</li>
        <li>The build price of a Custom project.</li>
        <li>Later months or years, part of a month, or the unused months of a yearly plan.</li>
      </ul>

      <h2>How to ask</h2>
      <p>
        Message us on WhatsApp {WHATSAPP_LABEL} or email <a href={`mailto:${TEAM_EMAIL}`}>{TEAM_EMAIL}</a> from your registered number or email.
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
