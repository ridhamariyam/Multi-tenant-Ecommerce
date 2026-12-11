import Link from 'next/link';
import type { ReactNode } from 'react';

import styles from './Home.module.css';

/** A picture with an optional phone crop (Size swaps below 750px). */
export function Picture({ src, mobile, alt, eager = false }: { src: string; mobile?: string | null; alt: string; eager?: boolean }) {
  return (
    <picture>
      {mobile && <source media="(max-width: 749px)" srcSet={mobile} />}
      <img src={src} alt={alt} loading={eager ? 'eager' : 'lazy'} fetchPriority={eager ? 'high' : undefined} />
    </picture>
  );
}

/** Size's contained banner: a picture inside the gutter, at its own aspect. */
export function ImageBanner({ picture, href, spaced = false }: { picture: ReactNode; href: string | null; spaced?: boolean }) {
  return (
    <section className={`${styles.row} ${styles.banner} ${spaced ? styles.bannerSpaced : ''}`}>
      {href ? <Link href={href}>{picture}</Link> : picture}
    </section>
  );
}

/** A typographic banner in the store's colours, for stores without artwork. */
export function TextBanner({
  tone,
  eyebrow,
  title,
  text,
  href,
  cta,
}: {
  tone: 'dark' | 'light';
  eyebrow: string;
  title: string;
  text: string;
  href: string | null;
  cta: string | null;
}) {
  const box = (
    <div className={`${styles.textBannerBox} ${tone === 'dark' ? styles.textBannerDark : styles.textBannerLight}`}>
      <p className={styles.textBannerEyebrow}>{eyebrow}</p>
      <h2 className={styles.textBannerTitle}>{title}</h2>
      <p className={styles.textBannerText}>{text}</p>
      {cta && <span className={styles.textBannerCta}>{cta}</span>}
    </div>
  );
  return (
    <section className={`${styles.row} ${styles.textBanner}`}>
      {href ? (
        <Link href={href} className={styles.textBannerLink}>
          {box}
        </Link>
      ) : (
        box
      )}
    </section>
  );
}

export interface GridItem {
  key: string;
  media: ReactNode;
  /** Extra layers over the picture (lookbook pins). */
  overlay?: ReactNode;
  title: string;
  text?: string | null;
  href: string;
  cta: string;
}

/** Size's banner grid: 3 (or 2) pictures, a light heading, an outline pill. */
export function BannerGrid({ items, columns = 3, label }: { items: GridItem[]; columns?: 2 | 3; label?: string }) {
  return (
    <section className={`${styles.row} ${styles.grid}`} aria-label={label}>
      {label && <h2 className={styles.srOnly}>{label}</h2>}
      <ul className={`${styles.gridList} ${columns === 2 ? styles.gridList2 : ''}`}>
        {items.map(item => (
          <li key={item.key} className={styles.gridItem}>
            <div className={styles.gridMedia}>
              <Link href={item.href} tabIndex={-1} aria-hidden="true">
                {item.media}
              </Link>
              {item.overlay}
            </div>
            <div className={styles.gridBody}>
              <h3 className={styles.heading}>{item.title}</h3>
              {item.text && <p className={styles.gridText}>{item.text}</p>}
              <Link href={item.href} className={`${styles.pill} ${styles.pillOutline}`}>
                <span>{item.cta}</span>
                <span className={styles.srOnly}>, {item.title}</span>
              </Link>
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Size's app call-out band above the footer, in Classic's accent. */
export function AppBand({ title, badges }: { title: string; badges: { src: string; alt: string; href: string }[] }) {
  return (
    <section className={styles.app}>
      <h2 className={styles.appTitle}>{title}</h2>
      <div className={styles.appBadges}>
        {badges.map(badge => (
          <Link key={badge.alt} href={badge.href}>
            {/* eslint-disable-next-line @next/next/no-img-element -- local demo asset */}
            <img src={badge.src} alt={badge.alt} loading="lazy" />
          </Link>
        ))}
      </div>
    </section>
  );
}
