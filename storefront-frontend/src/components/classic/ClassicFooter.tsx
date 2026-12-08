'use client';

import Link from 'next/link';

import { useAuth } from '@/context/AuthContext';
import { useBrand } from '@/context/BrandContext';
import { useSignInModal } from '@/context/SignInModalContext';

import { FacebookGlyph, InstagramGlyph, YoutubeGlyph } from '../theme/icons';
import { POLICY_LINKS } from '../theme/SiteFooter';
import WhatsAppButton from '../theme/WhatsAppButton';
import styles from './Classic.module.css';
import { ChevronGlyph } from './glyphs';

const SOCIALS = [
  { key: 'facebook', label: 'Facebook', glyph: <FacebookGlyph size={20} /> },
  { key: 'instagram', label: 'Instagram', glyph: <InstagramGlyph size={20} /> },
  { key: 'youtube', label: 'YouTube', glyph: <YoutubeGlyph size={20} /> },
];

const telHref = (phone: string) => `tel:${phone.replace(/[^\d+]/g, '')}`;

/**
 * Classic's footer (size.co.uk): black, three link columns (Help, More,
 * Policies) and a newsletter column with the socials. Offers go to customers
 * with an account (marketing consent lives there), so "Sign up" opens sign-in.
 */
export default function ClassicFooter() {
  const brand = useBrand();
  const { user } = useAuth();
  const { openSignIn } = useSignInModal();
  const site = brand.site;
  const year = new Date().getFullYear();
  const socials = SOCIALS.filter(s => site?.socials[s.key]);

  return (
    <div className={styles.root}>
      <footer className={styles.footer}>
        <div className={styles.footerGrid}>
          <nav aria-label="Help" className={styles.footerColumn}>
            <h2>Help</h2>
            <ul>
              <li><Link href="/contact">Help Hub</Link></li>
              <li><Link href="/policies/shipping-returns">Delivery</Link></li>
              <li><Link href="/policies/shipping-returns">Returns</Link></li>
              <li><Link href="/faq">FAQs</Link></li>
              <li><Link href="/track-order">Track my order</Link></li>
              <li><Link href="/contact">Contact Us</Link></li>
            </ul>
          </nav>

          <nav aria-label="More" className={styles.footerColumn}>
            <h2>More</h2>
            <ul>
              <li><Link href="/about">About Us</Link></li>
              {brand.navCategories.slice(0, 4).map(c => (
                <li key={c.href}><Link href={c.href}>{c.name}</Link></li>
              ))}
              <li><Link href="/products?sort=newest">New In</Link></li>
              <li><Link href="/products">Shop All</Link></li>
            </ul>
          </nav>

          <section aria-label="Policies and contact" className={styles.footerColumn}>
            <h2>Policies</h2>
            <ul>
              {POLICY_LINKS.map(link => (
                <li key={link.href}><Link href={link.href}>{link.label}</Link></li>
              ))}
              {site?.phone && <li><a href={telHref(site.phone)}>{site.phone}</a></li>}
              {site?.email && <li><a href={`mailto:${site.email}`}>{site.email}</a></li>}
              {site?.address && <li className={styles.footerAddress}>{site.address}</li>}
            </ul>
          </section>

          <section aria-label="Newsletter" className={`${styles.footerColumn} ${styles.newsletter}`}>
            <p className={styles.newsletterPitch}>
              Sign up for <strong>news &amp; offers</strong>
            </p>
            <p className={styles.newsletterCopy}>
              Hear about new arrivals, offers and events from {brand.name} first. Read our{' '}
              <Link href="/policies/privacy">privacy policy</Link>.
            </p>
            {user ? (
              <Link href="/account" className={styles.newsletterButton}>
                My account <ChevronGlyph />
              </Link>
            ) : (
              <button type="button" className={styles.newsletterButton} onClick={() => openSignIn()}>
                Sign up <ChevronGlyph />
              </button>
            )}
            {socials.length > 0 && (
              <ul className={styles.socials}>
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
        </div>

        <div className={styles.footerBottom}>
          <p>{site?.copyright || `© ${year} ${brand.name}`}</p>
          <p>
            Store by <a href="https://ecomme.in" target="_blank" rel="noopener noreferrer">Ecomme</a>
          </p>
        </div>
      </footer>
      {site?.whatsapp && <WhatsAppButton number={site.whatsapp} storeName={brand.name} />}
    </div>
  );
}
