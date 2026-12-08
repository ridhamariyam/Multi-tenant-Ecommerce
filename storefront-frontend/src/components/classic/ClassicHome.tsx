import Link from 'next/link';
import type { ReactNode } from 'react';

import type { StoreSite } from '@/lib/storefront/brand';
import type { HomeData } from '@/lib/storefront/home';
import type { ThemeDocument, ThemeSection } from '@/types/theme';

import { InstagramGlyph, StarGlyph, TrustGlyph } from '../theme/icons';
import styles from './Classic.module.css';
import ClassicHero from './ClassicHero';
import ClassicProductCard from './ClassicProductCard';
import { CardRow, ProductRow } from './ClassicRow';

/**
 * The Classic template's home page: the size.co.uk layout on the same theme
 * sections as every template (so the theme editor, history and plans work
 * unchanged). How each section type is drawn here:
 *
 *   hero_slider    → full-bleed hero banner, white "Shop Now" pill
 *   category_grid  → content cards: portrait tiles in a scrolling row
 *   product_rail   → products carousel (or a 4-up grid)
 *   promo_banner   → contained banner in the accent colour
 *   lookbook       → banner grid: 3 pictures, title, outline "Shop Now"
 *   instagram      → the orange band above the footer
 *   testimonials, trust_badges, rich_text → plain blocks in the same type
 *
 * A section with nothing to show renders nothing.
 */

interface Context {
  storeName: string;
  description: string | null;
  site: StoreSite;
  data: HomeData;
  eagerProducts: boolean;
}

const named = (text: string, store: string) => text.replaceAll('{store}', store);

function instagramHandle(url: string): string | null {
  try {
    const path = new URL(url).pathname.split('/').filter(Boolean)[0];
    return path ? `@${path}` : null;
  } catch {
    return null;
  }
}

type Renderer<T extends ThemeSection['type']> = (section: Extract<ThemeSection, { type: T }>, ctx: Context) => ReactNode;

const SECTIONS: { [T in ThemeSection['type']]: Renderer<T> } = {
  hero_slider: (section, { data, storeName, site, description }) => {
    if (data.banners.length > 0) return <ClassicHero banners={data.banners} settings={section.settings} />;
    return (
      <section className={styles.heroFallback}>
        <h1 className={styles.heroFallbackTitle}>{storeName}</h1>
        {(site.tagline || description) && <p className={styles.heroFallbackText}>{site.tagline || description}</p>}
        <Link href="/products" className={styles.pillLight}>
          {section.settings.button_label}
        </Link>
      </section>
    );
  },

  category_grid: (section, { data }) => {
    const categories = data.categories.slice(0, section.settings.limit);
    if (categories.length === 0) return null;
    return (
      <CardRow title={section.settings.title}>
        {categories.map(category => (
          <li key={category.id}>
            <Link href={category.href} className={styles.card}>
              {category.image ? (
                // eslint-disable-next-line @next/next/no-img-element -- store uploads, any host
                <img src={category.image} alt="" loading="lazy" />
              ) : (
                <span className={styles.cardInitial} aria-hidden="true">{category.name.slice(0, 1)}</span>
              )}
              <span className={styles.cardLabel}>{category.name}</span>
            </Link>
          </li>
        ))}
      </CardRow>
    );
  },

  product_rail: (section, { data, eagerProducts }) => {
    const { title, source, layout, limit, link } = section.settings;
    const products = (source === 'featured' ? data.featured : data.newest).slice(0, limit);
    if (products.length === 0) return null;
    return (
      <ProductRow title={title} link={link} layout={layout}>
        {products.map((product, i) => (
          <li key={product.id}>
            <ClassicProductCard product={product} eager={eagerProducts && i < 4} />
          </li>
        ))}
      </ProductRow>
    );
  },

  promo_banner: (section, { storeName }) => (
    <section className={styles.contained}>
      <div className={styles.containedInner}>
        <div>
          <h2 className={styles.containedTitle}>{named(section.settings.title, storeName)}</h2>
          {section.settings.text && <p className={styles.containedText}>{named(section.settings.text, storeName)}</p>}
        </div>
        <Link href={section.settings.link} className={styles.pill}>
          {section.settings.button_label}
        </Link>
      </div>
    </section>
  ),

  lookbook: (section, { data }) => {
    const looks = data.looks.filter(look => look.cover).slice(0, section.settings.limit);
    if (looks.length === 0) return null;
    return (
      <section className={styles.bannerGrid} aria-label={section.settings.title}>
        <h2 className={styles.visuallyHidden}>{section.settings.title}</h2>
        <ul className={styles.bannerList}>
          {looks.map(look => {
            const shop = look.pieces[0]?.href ?? '/products';
            return (
              <li key={look.id} className={styles.banner}>
                <div className={styles.bannerMedia}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- store uploads, any host */}
                  <img src={look.cover!} alt={look.title} loading="lazy" />
                  {look.pieces.map((piece, i) => (
                    <Link
                      key={piece.href + i}
                      href={piece.href}
                      className={styles.bannerPin}
                      // Pin positions are per-look data, not styling.
                      style={{ left: `${piece.x * 100}%`, top: `${piece.y * 100}%` }}
                      aria-label={`${i + 1}: ${piece.name}`}>
                      {i + 1}
                    </Link>
                  ))}
                </div>
                <h3 className={styles.bannerTitle}>{look.title}</h3>
                {look.description && <p className={styles.bannerText}>{look.description}</p>}
                <Link href={shop} className={styles.pill}>
                  Shop Now
                </Link>
              </li>
            );
          })}
        </ul>
      </section>
    );
  },

  testimonials: (section, { data }) => {
    const reviews = data.reviews.slice(0, section.settings.limit);
    if (reviews.length === 0) return null;
    return (
      <section className={styles.plain}>
        <div className={styles.sectionHead}>
          <h2 className={styles.sectionTitle}>{section.settings.title}</h2>
        </div>
        <ul className={styles.quoteGrid}>
          {reviews.map(review => (
            <li key={review.id} className={styles.quote}>
              <span className={styles.stars} aria-label={`${review.rating} out of 5 stars`}>
                {[1, 2, 3, 4, 5].map(n => (
                  <StarGlyph key={n} filled={n <= review.rating} />
                ))}
              </span>
              {review.title && <p className={styles.quoteTitle}>{review.title}</p>}
              <blockquote>{review.comment}</blockquote>
              <p className={styles.quoteMeta}>
                {review.verified ? 'Verified buyer' : 'Customer'} · <Link href={review.productHref}>{review.productName}</Link>
              </p>
            </li>
          ))}
        </ul>
      </section>
    );
  },

  instagram: (section, { site }) => {
    const url = site.socials.instagram;
    if (!url) return null;
    const handle = instagramHandle(url);
    return (
      <section className={styles.band}>
        <div className={styles.bandInner}>
          <div>
            <h2 className={styles.bandTitle}>{section.settings.title}</h2>
            {section.settings.text && <p className={styles.bandText}>{section.settings.text}</p>}
          </div>
          <a href={url} target="_blank" rel="noopener noreferrer" className={styles.bandButton}>
            <InstagramGlyph size={18} />
            {handle ? `Follow ${handle}` : 'Follow us'}
          </a>
        </div>
      </section>
    );
  },

  trust_badges: section => (
    <section className={styles.trust} aria-label="Why shop with us">
      <ul>
        {section.settings.items.map(item => (
          <li key={item.title}>
            <TrustGlyph icon={item.icon} />
            <span className={styles.trustTitle}>{item.title}</span>
            {item.text && <span className={styles.trustText}>{item.text}</span>}
          </li>
        ))}
      </ul>
    </section>
  ),

  rich_text: (section, { description }) => {
    const text = section.settings.text || (section.settings.use_store_description ? description : null);
    if (!text && !section.settings.title) return null;
    return (
      <section className={`${styles.plain} ${styles.richText}`}>
        {section.settings.title && (
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>{section.settings.title}</h2>
          </div>
        )}
        {text && <p>{text}</p>}
      </section>
    );
  },
};

function render(section: ThemeSection, ctx: Context): ReactNode {
  const draw = SECTIONS[section.type] as Renderer<typeof section.type>;
  return draw(section as never, ctx);
}

export default function ClassicHome({
  theme,
  storeName,
  description,
  site,
  data,
}: {
  theme: ThemeDocument;
  storeName: string;
  description: string | null;
  site: StoreSite;
  data: HomeData;
}) {
  const sections = theme.sections.filter(section => section.enabled);
  const eagerProducts = sections[0]?.type !== 'hero_slider';
  const ctx: Context = { storeName, description, site, data, eagerProducts };
  const fallbackHero = sections[0]?.type === 'hero_slider' && data.banners.length === 0;
  return (
    <div className={styles.root}>
      {!fallbackHero && <h1 className={styles.visuallyHidden}>{storeName}</h1>}
      {sections.map(section => (
        <div key={section.id} data-section={section.type}>
          {render(section, ctx)}
        </div>
      ))}
    </div>
  );
}
