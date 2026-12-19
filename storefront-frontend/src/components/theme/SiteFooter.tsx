'use client';

import Link from 'next/link';

import { useBrand } from '@/context/BrandContext';

import { FacebookGlyph, InstagramGlyph, YoutubeGlyph } from './icons';
import styles from './Theme.module.css';
import WhatsAppButton from './WhatsAppButton';

/** Footer links to the store's policy pages (the policy generator writes them). */
export const POLICY_LINKS = [
  { label: 'Privacy policy', href: '/policies/privacy' },
  { label: 'Terms of service', href: '/policies/terms' },
  { label: 'Shipping & returns', href: '/policies/shipping-returns' },
];

const SOCIALS = [
  { key: 'instagram', label: 'Instagram', glyph: <InstagramGlyph size={20} /> },
  { key: 'facebook', label: 'Facebook', glyph: <FacebookGlyph size={20} /> },
  { key: 'youtube', label: 'YouTube', glyph: <YoutubeGlyph size={20} /> },
];

const telHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, '')}`;

/** Store details, shop and help links, policies and contact, then the WhatsApp button. */
export default function SiteFooter() {
  const brand = useBrand();
  const site = brand.site;
  const year = new Date().getFullYear();
  const socials = SOCIALS.filter(s => site?.socials[s.key]);

  return (
    <>
      <footer className={styles.footer}>
        <div className={styles.footerGrid}>
          <section className={styles.footerBrand} aria-label={brand.name}>
            <p className={styles.footerName}>{brand.name}</p>
            {site?.tagline && <p className={styles.footerTagline}>{site.tagline}</p>}
            {socials.length > 0 && (
              <ul className={styles.footerSocials}>
                {socials.map(s => (
                  <li key={s.key}>
                    <a href={site!.socials[s.key]} target="_blank" rel="noopener noreferrer" aria-label={`${brand.name} on ${s.label}`}>
                      {s.glyph}
                    </a>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <nav aria-label="Shop" className={styles.footerColumn}>
            <h2>Shop</h2>
            <ul>
              {brand.navCategories.slice(0, 5).map(c => (
                <li key={c.href}>
                  <Link href={c.href}>{c.name}</Link>
                </li>
              ))}
              <li><Link href="/products">All products</Link></li>
              <li><Link href="/products?sort=newest">New arrivals</Link></li>
            </ul>
          </nav>

          <nav aria-label="Help" className={styles.footerColumn}>
            <h2>Help</h2>
            <ul>
              <li><Link href="/track-order">Track your order</Link></li>
              <li><Link href="/faq">FAQs</Link></li>
              <li><Link href="/about">About us</Link></li>
              {POLICY_LINKS.map(link => (
                <li key={link.href}><Link href={link.href}>{link.label}</Link></li>
              ))}
            </ul>
          </nav>

          <section aria-label="Contact" className={styles.footerColumn}>
            <h2>Contact</h2>
            <ul>
              {site?.phone && <li><a href={telHref(site.phone)}>{site.phone}</a></li>}
              {site?.email && <li><a href={`mailto:${site.email}`}>{site.email}</a></li>}
              {site?.address && <li className={styles.footerAddress}>{site.address}</li>}
              <li><Link href="/contact">Write to us</Link></li>
            </ul>
          </section>
        </div>

        <div className={styles.footerBottom}>
          <p>{site?.copyright || `© ${year} ${brand.name}`}</p>
          <p className={styles.footerPowered}>
            Store by <a href="https://ecommee.online" target="_blank" rel="noopener noreferrer">Ecommee</a>
          </p>
        </div>
      </footer>
      {site?.whatsapp && <WhatsAppButton number={site.whatsapp} storeName={brand.name} />}
    </>
  );
}
