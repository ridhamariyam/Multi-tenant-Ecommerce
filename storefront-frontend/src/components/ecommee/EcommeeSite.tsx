import Link from 'next/link';

import type { PlatformHome, StoreSite } from '@/lib/storefront/brand';

import { SALES_PHONE_LABEL, SALES_TEL } from './contact';
import { startAction } from './start';
import styles from './Ecommee.module.css';

const NAV = [
  { href: '/#offer', label: 'Basic plan' },
  { href: '/#templates', label: 'Templates' },
  { href: '/#pricing', label: 'Pricing' },
  { href: '/#about', label: 'About us' },
  { href: '/try', label: 'Try Basic' },
];

/**
 * The Ecommee website's header and footer: on the platform's root domain
 * (ecommee.online) in place of a shop's. Brand stores never see this.
 */
export default function EcommeeSite({
  home,
  site,
  children,
}: Readonly<{ home: PlatformHome; site: StoreSite; children: React.ReactNode }>) {
  const start = startAction(home.signupUrl, 'Start with Basic', { plan: 'Basic' });
  const create = startAction(home.signupUrl, 'Create your store');
  const year = new Date().getFullYear();
  return (
    <div className={styles.site}>
      <header className={styles.header}>
        <div className={styles.bar}>
          <Link href="/" className={styles.wordmark} aria-label="Ecommee home">
            Ecommee
          </Link>
          <nav className={styles.nav} aria-label="Ecommee">
            {NAV.map(item => (
              <a key={item.href} href={item.href}>
                {item.label}
              </a>
            ))}
          </nav>
          <div className={styles.headerActions}>
            <a href={home.consoleUrl} className={styles.signIn}>
              Log in
            </a>
            <a {...start.link} className={styles.ctaSmall}>
              {start.label}
            </a>
          </div>
        </div>
      </header>

      <div className={styles.main}>{children}</div>

      <footer className={styles.footer}>
        <div className={styles.footerInner}>
          <div className={styles.footerBrand}>
            <span className={styles.wordmarkLight}>Ecommee</span>
            <p>Your own online store, with payments, cash on delivery and shipping, run from one dashboard.</p>
          </div>
          <div className={styles.footerCol}>
            <h2>Ecommee</h2>
            {NAV.map(item => (
              <a key={item.href} href={item.href}>
                {item.label}
              </a>
            ))}
            <a href={home.demoUrl}>The Basic demo store</a>
          </div>
          <div className={styles.footerCol}>
            <h2>For store owners</h2>
            <a {...create.link}>{create.label}</a>
            <a href={home.consoleUrl}>Log in to your dashboard</a>
          </div>
          <div className={styles.footerCol}>
            <h2>Contact</h2>
            <a href={SALES_TEL}>{SALES_PHONE_LABEL}</a>
            {site.email && <a href={`mailto:${site.email}`}>{site.email}</a>}
            {site.phone && <a href={`tel:${site.phone.replace(/\s+/g, '')}`}>{site.phone}</a>}
            {site.whatsapp && (
              <a href={`https://wa.me/${site.whatsapp.replace(/\D/g, '')}`} target="_blank" rel="noreferrer">
                WhatsApp
              </a>
            )}
            <Link href="/policies/privacy">Privacy policy</Link>
            <Link href="/policies/terms">Terms of service</Link>
          </div>
        </div>
        <p className={styles.copyright}>© {year} Ecommee</p>
      </footer>
    </div>
  );
}
