'use client';

import Link from 'next/link';

import { useAuth } from '@/context/AuthContext';
import { useBrand } from '@/context/BrandContext';
import { useSignInModal } from '@/context/SignInModalContext';
import type { ClassicFooterDemo } from '@/lib/storefront/sizeDemo';

import { FacebookGlyph, InstagramGlyph, YoutubeGlyph } from '../theme/icons';
import { POLICY_LINKS } from '../theme/SiteFooter';
import WhatsAppButton from '../theme/WhatsAppButton';
import styles from './Classic.module.css';
import { ChevronGlyph, RatingStar, TikTokGlyph, UkFlag } from './glyphs';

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
const DEMO_GLYPHS = {
  facebook: <FacebookGlyph size={20} />,
  instagram: <InstagramGlyph size={20} />,
  tiktok: <TikTokGlyph size={20} />,
  youtube: <YoutubeGlyph size={20} />,
};

/** The size.co.uk footer exactly, from the local demo content. */
function DemoFooter({ demo }: { demo: ClassicFooterDemo }) {
  return (
    <div className={styles.root}>
      <footer className={styles.footer}>
        <div className={`${styles.footerGrid} ${demo.about ? styles.footerGridAbout : ''}`}>
          {demo.about && (
            <section aria-label="About" className={`${styles.footerColumn} ${styles.footerAbout}`}>
              <Link href="/" aria-label={`${demo.about.alt} home`}>
                {/* eslint-disable-next-line @next/next/no-img-element -- local store asset */}
                <img src={demo.about.logo} alt={demo.about.alt} className={styles.footerLogo} loading="lazy" />
              </Link>
              <p>{demo.about.text}</p>
            </section>
          )}
          {demo.columns.map(column => (
            <nav key={column.title} aria-label={column.title} className={styles.footerColumn}>
              <h2>{column.title}</h2>
              <ul>
                {column.links.map(link => (
                  <li key={link.label}>
                    <Link href={link.href}>{link.label}</Link>
                  </li>
                ))}
              </ul>
            </nav>
          ))}
          <section aria-label="Newsletter" className={`${styles.footerColumn} ${styles.newsletter}`}>
            <p className={styles.newsletterPitch}>
              {demo.pitchLead}
              <strong>{demo.pitchStrong}</strong>
            </p>
            <p className={styles.newsletterCopy}>
              {demo.copy}
              <Link href="/policies/privacy">{demo.privacyLabel}</Link>
            </p>
            {/* Demo only: the address isn't sent anywhere. */}
            {demo.emailPlaceholder && (
              <form className={styles.newsletterForm} onSubmit={event => event.preventDefault()}>
                <input type="email" placeholder={demo.emailPlaceholder} aria-label="Email Address" />
                <button type="submit" aria-label="Sign up">
                  <ChevronGlyph />
                </button>
              </form>
            )}
            {demo.rating && (
            <div className={styles.rating}>
              <span className={styles.ratingBrand}>
                <RatingStar /> Trustpilot
              </span>
              <span className={styles.ratingStars} aria-label={`TrustScore ${demo.rating.score} out of 5`}>
                {[1, 2, 3, 4, 5].map(n => (
                  <span key={n} data-off={n === 5}>
                    <RatingStar />
                  </span>
                ))}
              </span>
              <span className={styles.ratingMeta}>
                TrustScore {demo.rating.score} | <a href="#">{demo.rating.reviews}</a>
              </span>
            </div>
            )}
            <ul className={styles.socials}>
              {demo.socials.map(s => (
                <li key={s.network}>
                  <a href={s.href ?? '#'} aria-label={s.label} {...(s.href && { target: '_blank', rel: 'noopener noreferrer' })}>
                    {DEMO_GLYPHS[s.network]}
                  </a>
                </li>
              ))}
            </ul>
          </section>
        </div>
        <div className={styles.footerBottom}>
          <div className={styles.footerBottomLeft}>
            {demo.logo && (
              // eslint-disable-next-line @next/next/no-img-element -- local client asset
              <img className={styles.footerLogo} src={demo.logo.src} alt={demo.logo.alt} />
            )}
            <p>{demo.copyright}</p>
            {demo.region && (
              <span className={styles.footerRegion}>
                <UkFlag /> {demo.region} <ChevronGlyph size={12} direction="down" />
              </span>
            )}
          </div>
          {demo.paymentLabels && demo.paymentLabels.length > 0 && (
            <ul className={styles.paymentChips} aria-label="Payment methods">
              {demo.paymentLabels.map(label => (
                <li key={label}>{label}</li>
              ))}
            </ul>
          )}
          {demo.payments.length > 0 && (
          <ul className={styles.payments} aria-label="Payment methods">
            {demo.payments.map(p => (
              <li key={p.alt}>
                {/* eslint-disable-next-line @next/next/no-img-element -- local demo asset */}
                <img src={p.src} alt={p.alt} />
              </li>
            ))}
          </ul>
          )}
        </div>
      </footer>
    </div>
  );
}

export default function ClassicFooter({ demo = null }: { demo?: ClassicFooterDemo | null }) {
  if (demo) return <DemoFooter demo={demo} />;
  return <StoreFooter />;
}

function StoreFooter() {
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
            {brand.customerAccounts &&
              (user ? (
                <Link href="/account" className={styles.newsletterButton}>
                  My account <ChevronGlyph />
                </Link>
              ) : (
                <button type="button" className={styles.newsletterButton} onClick={() => openSignIn()}>
                  Sign up <ChevronGlyph />
                </button>
              ))}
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
            Store by <a href="https://ecommee.online" target="_blank" rel="noopener noreferrer">Ecomme</a>
          </p>
        </div>
      </footer>
      {site?.whatsapp && <WhatsAppButton number={site.whatsapp} storeName={brand.name} />}
    </div>
  );
}
