import Link from 'next/link';

import { LegalPage } from '@/components/ecommee/site/Legal';
import { pageMeta } from '@/components/ecommee/site/meta';
import { Unsure } from '@/components/ecommee/site/Parts';
import { legalEntity, TEAM_EMAIL } from '@/components/ecommee/site/site';

export const metadata = pageMeta({
  title: 'Privacy policy | Ecommee',
  description: 'How Ecommee collects, uses and protects the information of businesses that use our online stores and of visitors to ecommee.online.',
  path: '/privacy',
  card: 'legal',
});

export default function PrivacyPage() {
  const officer = legalEntity().grievanceOfficer;
  return (
    <LegalPage title="Privacy policy" path="/privacy" crumb="Privacy policy">
      <p>This policy explains what information we collect when you visit ecommee.online or use Ecommee for your business, and what we do with it.</p>

      <h2>What we collect</h2>
      <ul>
        <li><strong>When you contact us:</strong> your name, business name, phone or WhatsApp number, what you sell and anything you write to us.</li>
        <li><strong>When you sign up for a store:</strong> your name, email, phone number, business details, logo, product information and photos, and delivery and payment settings.</li>
        <li><strong>When you pay us:</strong> payments are processed by Razorpay. We receive a record of the payment (amount, date, reference); we never see or store your card or bank details.</li>
        <li><strong>When you use the website or dashboard:</strong> technical information such as your IP address, browser and the pages you open, kept in server logs to keep the service secure and working.</li>
      </ul>

      <h2>How we use it</h2>
      <ul>
        <li>To reply to your enquiry and talk to you about Ecommee.</li>
        <li>To build, run and support your store, and to send you service messages (payments due, receipts, new orders, your daily summary, domain expiry reminders).</li>
        <li>To keep accounts secure and prevent misuse.</li>
        <li>To meet legal, tax and accounting requirements.</li>
      </ul>
      <p>We do not sell your information, and we do not use it for anything unrelated to Ecommee.</p>

      <h2>Your customers’ information</h2>
      <p>
        When shoppers buy from a store that runs on Ecommee, the store’s owner decides what is collected and how it is used. We store and process that
        information for the store owner, to run their store (orders, delivery addresses, payments). Shoppers with questions about their data should contact
        the store they bought from.
      </p>

      <h2>Who we share it with</h2>
      <ul>
        <li>Razorpay, to process payments.</li>
        <li>The companies that host our servers, store files and send our emails, only as needed to run the service.</li>
        <li>Authorities, when the law requires it.</li>
      </ul>

      <h2>Cookies</h2>
      <p>
        We use the cookies needed for the site and dashboard to work, such as keeping you signed in.{' '}
        <Unsure>If we use Google Analytics on ecommee.online, it sets cookies to count visits and see which pages are useful; it does not identify you to us.</Unsure>
      </p>

      <h2>How long we keep it</h2>
      <p>
        <Unsure>We keep your information while you use Ecommee and for as long as we need it for legal, tax and accounting reasons afterwards. Enquiries that do not become customers are deleted within 12 months.</Unsure>
      </p>

      <h2>Your choices and rights</h2>
      <p>
        You can ask us for a copy of your information, ask us to correct it, or ask us to delete it, by emailing <a href={`mailto:${TEAM_EMAIL}`}>{TEAM_EMAIL}</a>. We
        will answer within 30 days. <Unsure>We follow India’s Digital Personal Data Protection Act, 2023.</Unsure>
      </p>

      <h2>Keeping it safe</h2>
      <p>Information is sent over encrypted connections (HTTPS), dashboard access needs a password, and only the people who need it can see it.</p>

      <h2>Grievance officer</h2>
      <p>
        {officer ? `Name: ${officer}. ` : ''}Email: {TEAM_EMAIL}. We acknowledge complaints within 48 hours and resolve them within 30 days.
      </p>

      <h2>Changes</h2>
      <p>
        If we change this policy we will update the date at the top and, for important changes, tell our customers by email. See also our{' '}
        <Link href="/terms">Terms of service</Link>.
      </p>
    </LegalPage>
  );
}
