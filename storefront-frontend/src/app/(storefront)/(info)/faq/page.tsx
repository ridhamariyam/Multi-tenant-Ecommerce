import type { Metadata } from 'next';
import Link from 'next/link';

import { apiRequest } from '@/lib/api/client';
import { brandName, getBrand, getStoreContact } from '@/lib/storefront/brand';

import styles from '../Info.module.css';

export async function generateMetadata(): Promise<Metadata> {
  return {
    title: 'FAQs',
    alternates: { canonical: '/faq' },
    description: `Answers to common questions about ordering, shipping, returns and sizing at ${await brandName()}.`,
  };
}

type Faq = { q: string; a: string };
type FaqCategory = { id: string; name: string; faqs: { id: string; question: string; answer: string }[] };

/** The merchant's published FAQs (CMS), or [] when none / unreachable. */
async function merchantFaqs(): Promise<Faq[]> {
  try {
    const groups = await apiRequest<FaqCategory[]>('/storefront/cms/faqs', { cache: 'no-store' });
    return groups.flatMap(group => group.faqs.map(item => ({ q: item.question, a: item.answer })));
  } catch {
    return [];
  }
}

/** Default answers, shown until the merchant publishes their own FAQs. */
const DEFAULT_FAQS: Faq[] = [
  {
    q: 'How long does shipping take?',
    a: 'Orders are dispatched within 1–2 business days and typically arrive within 3–7 business days, depending on your location.',
  },
  {
    q: 'What is your returns policy?',
    a: 'Unworn items with tags intact can be returned within 14 days of delivery. Start a return from your account under My Orders.',
  },
  {
    q: 'How do I choose the right size?',
    a: 'Each product page carries a size guide with measurements. If you are between sizes, we recommend sizing up.',
  },
  {
    q: 'Which payment methods do you accept?',
    a: '{PAYMENTS}',
  },
  {
    q: 'Can I change or cancel my order?',
    a: 'Orders can be cancelled from My Orders until they are dispatched. For any other change, contact us as soon as possible.',
  },
  {
    q: 'How do I track my order?',
    a: 'Use Track Order (link in the footer) with your order number and phone number, or see My Orders in your account.',
  },
];

export default async function FaqPage() {
  const [own, brand, contact] = await Promise.all([merchantFaqs(), getBrand(), getStoreContact()]);
  const payments = brand?.onlinePayments
    ? 'We accept UPI, credit and debit cards, net banking and cash on delivery — with or without an account.'
    : 'We currently accept cash on delivery.';
  const faqs = own.length ? own : DEFAULT_FAQS.map(item => ({ ...item, a: item.a.replace('{PAYMENTS}', payments) }));

  return (
    <div className={styles.page}>
      <div className={styles.wrap}>
        <p className={styles.kicker}>Help</p>
        <h1 className={styles.title}>Frequently asked questions.</h1>
        <p className={styles.lead}>
          Everything you need to know about ordering, shipping, returns and sizing. Still stuck?{' '}
          {contact.email ? (
            <>
              Write to us at <a href={`mailto:${contact.email}`}>{contact.email}</a>.
            </>
          ) : (
            <Link href="/contact">Get in touch</Link>
          )}
        </p>
        <div>
          {faqs.map(item => (
            <div key={item.q} className={styles.faqItem}>
              <p className={styles.faqQ}>{item.q}</p>
              <p className={styles.faqA}>{item.a}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
