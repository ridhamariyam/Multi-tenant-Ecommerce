import type { Metadata } from 'next';
import Link from 'next/link';

import { brandName, getBrand, getStoreContact } from '@/lib/storefront/brand';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';

import styles from '../Info.module.css';

export async function generateMetadata(): Promise<Metadata> {
  const name = await brandName();
  return {
    title: 'Contact',
    alternates: { canonical: '/contact' },
    description: `Reach ${name} for help with orders, sizing, returns and anything else.`,
  };
}

export default async function ContactPage() {
  const [name, contact, brand] = await Promise.all([brandName(), getStoreContact(), getBrand()]);
  // A client store promises no reply time or returns it hasn't set; the demo's wording stays as it was.
  const clientStore = !!brand && brand.slug !== DEMO_STORE_SLUG;
  const hasDirect = Boolean(contact.email || contact.phone || contact.whatsapp);

  return (
    <div className={styles.page}>
      <div className={styles.wrap}>
        <p className={styles.kicker}>Contact</p>
        <h1 className={styles.title}>Write to the {name} team.</h1>
        <p className={styles.lead}>
          {clientStore
            ? 'For help with an order, sizing or anything else, get in touch below. Include your order number if your question is about an order.'
            : `For help with an order, sizing, returns or anything else, reach out and a member of the
          team will get back to you within one business day. Include your order number if your
          question is about an order.`}
        </p>
        <div className={styles.contactGrid}>
          {contact.email && (
            <div className={styles.contactCard}>
              <p className={styles.contactLabel}>Email</p>
              <p className={styles.contactValue}>
                <a href={`mailto:${contact.email}`}>{contact.email}</a>
              </p>
            </div>
          )}
          {contact.phone && (
            <div className={styles.contactCard}>
              <p className={styles.contactLabel}>Phone</p>
              <p className={styles.contactValue}>
                <a href={`tel:${contact.phone.replace(/\s+/g, '')}`}>{contact.phone}</a>
              </p>
            </div>
          )}
          {contact.whatsapp && (
            <div className={styles.contactCard}>
              <p className={styles.contactLabel}>WhatsApp</p>
              <p className={styles.contactValue}>
                <a href={`https://wa.me/${contact.whatsapp.replace(/\D/g, '')}`} rel="noopener noreferrer" target="_blank">
                  {contact.whatsapp}
                </a>
              </p>
            </div>
          )}
          <div className={styles.contactCard}>
            <p className={styles.contactLabel}>Orders</p>
            <p className={styles.contactValue}>
              <Link href="/track-order">Track an order</Link>
            </p>
          </div>
          {contact.address && (
            <div className={styles.contactCard}>
              <p className={styles.contactLabel}>Address</p>
              <p className={styles.contactValue}>{contact.address}</p>
            </div>
          )}
        </div>
        {!hasDirect && (
          <p className={styles.lead}>
            Signed-in customers can also find help for each order under{' '}
            <Link href="/account/orders">My Orders</Link>.
          </p>
        )}
      </div>
    </div>
  );
}
