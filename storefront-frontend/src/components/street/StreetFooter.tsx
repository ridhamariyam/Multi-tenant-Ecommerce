'use client';

import Link from 'next/link';

import { ArrowRightIcon } from '@/app/(storefront)/(home)/home/_components/luxe/Icons';
import { useBrand } from '@/context/BrandContext';

import styles from './Street.module.css';

const HELP_LINKS = [
  { label: 'Contact Us', href: '/contact' },
  { label: 'FAQs', href: '/faq' },
  { label: 'Track My Order', href: '/track-order' },
  { label: 'Shipping & Returns', href: '/policies/shipping-returns' },
];

const MORE_LINKS = [
  { label: 'About Us', href: '/about' },
  { label: 'My Account', href: '/account' },
  { label: 'My Orders', href: '/account/orders' },
  { label: 'Wishlist', href: '/wishlist' },
];

const POLICY_LINKS = [
  { label: 'Privacy Policy', href: '/policies/privacy' },
  { label: 'Terms & Conditions', href: '/policies/terms' },
];

/** Payment options the storefront checkout offers. */
const PAYMENTS = ['UPI', 'VISA', 'Mastercard', 'RuPay', 'Net Banking', 'COD'];

function Column({ title, links }: { title: string; links: { label: string; href: string }[] }) {
  return (
    <div>
      <p className={styles.footerHeading}>{title}</p>
      <ul className={styles.footerLinks}>
        {links.map(link => (
          <li key={link.label}>
            <Link href={link.href}>{link.label}</Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Street theme footer: orange order-tracking band, black link columns, legal and payments. */
export default function StreetFooter() {
  const brand = useBrand();
  const shopLinks = [
    { label: 'New In', href: '/products?sort=newest' },
    ...brand.navCategories.slice(0, 5).map(category => ({ label: category.name, href: category.href })),
    { label: 'Shop All', href: '/products' },
  ];
  const contact = brand.contactEmail
    ? { href: `mailto:${brand.contactEmail}`, label: brand.contactEmail }
    : brand.contactPhone
      ? { href: `tel:${brand.contactPhone.replace(/\s+/g, '')}`, label: brand.contactPhone }
      : { href: '/contact', label: 'Send us a message' };

  return (
    <div className={styles.root}>
      <section className={styles.appBand} aria-label="Order tracking">
        <div className={`${styles.container} ${styles.appBandInner}`}>
          <p className={styles.appBandTitle}>Where&apos;s my order?</p>
          <div className={styles.appBandLinks}>
            <Link href="/track-order" className={styles.appBandLink}>
              Track an order
            </Link>
            <Link href="/account/orders" className={styles.appBandLink}>
              My orders
            </Link>
          </div>
        </div>
      </section>

      <footer className={styles.footer}>
        <div className={`${styles.container} ${styles.footerGrid}`}>
          <Column title="Help" links={HELP_LINKS} />
          <Column title="Shop" links={shopLinks} />
          <Column title="More" links={[...MORE_LINKS, ...POLICY_LINKS]} />
          <div>
            <p className={styles.footerPitch}>
              Questions? <strong>We&apos;re here to help</strong>
            </p>
            <p className={styles.footerCopy}>
              Get in touch with the {brand.name} team about sizes, orders and returns. Read our{' '}
              <Link href="/policies/privacy">privacy policy</Link>.
            </p>
            {contact.href.startsWith('/') ? (
              <Link href={contact.href} className={styles.footerContactRow}>
                <span>{contact.label}</span>
                <ArrowRightIcon size={16} />
              </Link>
            ) : (
              <a href={contact.href} className={styles.footerContactRow}>
                <span>{contact.label}</span>
                <ArrowRightIcon size={16} />
              </a>
            )}
          </div>
        </div>

        <div className={`${styles.container} ${styles.footerBottom}`}>
          <p className={styles.footerLegal}>
            Copyright &copy;{new Date().getFullYear()} {brand.name}. All rights reserved
          </p>
          <ul className={styles.footerPayments} aria-label="Payment methods">
            {PAYMENTS.map(method => (
              <li key={method}>{method}</li>
            ))}
          </ul>
        </div>
      </footer>
    </div>
  );
}
