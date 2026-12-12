import Link from 'next/link';
import type { ReactNode } from 'react';

import type { StoreSite } from '@/lib/storefront/brand';
import type { HomeData } from '@/lib/storefront/home';
import type { ThemeDocument, ThemeSection } from '@/types/theme';

import Carousel from './Carousel';
import HeroBlocks from './HeroBlocks';
import HeroSlider from './HeroSlider';
import { InstagramGlyph, StarGlyph, TrustGlyph } from './icons';
import ProductTile from './ProductTile';
import styles from './Theme.module.css';

/**
 * The home page of every template except Classic: the published theme's
 * enabled sections, in order. A section whose content isn't there yet (no
 * looks, no reviews, no Instagram link) is left out rather than shown empty.
 * The section registry (SECTIONS below) is the one place a new section type is
 * drawn; see docs/adding-a-template.md.
 */

interface Context {
  storeName: string;
  description: string | null;
  site: StoreSite;
  data: HomeData;
  eagerProducts: boolean;
}

const named = (text: string, store: string) => text.replaceAll('{store}', store);

function SectionHead({ title, link, linkLabel = 'View all' }: { title: string; link?: string | null; linkLabel?: string }) {
  return (
    <div className={styles.sectionHead}>
      <h2 className={styles.sectionTitle}>{title}</h2>
      {link && (
        <Link href={link} className={styles.sectionLink}>
          {linkLabel}
        </Link>
      )}
    </div>
  );
}

function instagramHandle(url: string): string | null {
  try {
    const path = new URL(url).pathname.split('/').filter(Boolean)[0];
    return path ? `@${path}` : null;
  } catch {
    return null;
  }
}

type Renderer<T extends ThemeSection['type']> = (
  section: Extract<ThemeSection, { type: T }>,
  ctx: Context,
) => ReactNode;

const SECTIONS: { [T in ThemeSection['type']]: Renderer<T> } = {
  hero_slider: (section, { data, storeName, site, description }) => {
    if (data.banners.length > 0) {
      // Themes saved before the layout setting have none: they are sliders.
      return (section.settings.layout ?? 'slider') === 'slider' ? (
        <HeroSlider banners={data.banners} settings={section.settings} />
      ) : (
        <HeroBlocks banners={data.banners} settings={section.settings} />
      );
    }
    // No banners yet: the store's name over its accent colour, so a new store still opens well.
    return (
      <section className={styles.heroFallback} data-height={section.settings.height}>
        <p className={styles.heroFallbackEyebrow}>Welcome to</p>
        <h1 className={styles.heroFallbackTitle}>{storeName}</h1>
        {(site.tagline || description) && <p className={styles.heroFallbackText}>{site.tagline || description}</p>}
        <Link href="/products" className={styles.button}>
          {section.settings.button_label}
        </Link>
      </section>
    );
  },

  category_grid: (section, { data, storeName }) => {
    const categories = data.categories.slice(0, section.settings.limit);
    if (categories.length === 0) return null;
    const { style } = section.settings;
    if (style === 'panels') {
      return (
        <section className={styles.panelSection}>
          <h2 className={styles.visuallyHidden}>{named(section.settings.title, storeName)}</h2>
          <ul className={styles.panels} data-count={categories.length}>
            {categories.map(category => (
              <li key={category.id}>
                <Link href={category.href} className={styles.panel}>
                  {category.image ? (
                    // eslint-disable-next-line @next/next/no-img-element -- store uploads, any host
                    <img src={category.image} alt="" loading="lazy" />
                  ) : (
                    <span className={styles.tilePlaceholder} aria-hidden="true">{category.name.slice(0, 1)}</span>
                  )}
                  <span className={styles.panelLabel}>Shop {category.name}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      );
    }
    return (
      <section className={styles.section}>
        <SectionHead title={named(section.settings.title, storeName)} />
        <ul className={style === 'circles' ? styles.circles : styles.categoryGrid}>
          {categories.map(category => (
            <li key={category.id}>
              <Link href={category.href} className={styles.category}>
                <span className={styles.categoryMedia}>
                  {category.image ? (
                    // eslint-disable-next-line @next/next/no-img-element -- store uploads, any host
                    <img src={category.image} alt="" loading="lazy" />
                  ) : (
                    <span className={styles.tilePlaceholder} aria-hidden="true">{category.name.slice(0, 1)}</span>
                  )}
                </span>
                <span className={styles.categoryName}>{category.name}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
    );
  },

  product_rail: (section, { data, eagerProducts, storeName }) => {
    const { source, layout, limit, link } = section.settings;
    const title = named(section.settings.title, storeName);
    const products = (source === 'featured' ? data.featured : data.newest).slice(0, limit);
    if (products.length === 0) return null;
    return (
      <section className={styles.section}>
        <SectionHead title={title} link={link} />
        {layout === 'carousel' ? (
          <Carousel label={title}>
            {products.map((product, i) => (
              <div role="listitem" key={product.id} className={styles.carouselItem}>
                <ProductTile product={product} eager={i < 4} />
              </div>
            ))}
          </Carousel>
        ) : (
          <ul className={styles.productGrid}>
            {products.map((product, i) => (
              <li key={product.id}>
                <ProductTile product={product} eager={eagerProducts && i < 4} />
              </li>
            ))}
          </ul>
        )}
      </section>
    );
  },

  lookbook: (section, { data, storeName }) => {
    const looks = data.looks.filter(look => look.cover).slice(0, section.settings.limit);
    if (looks.length === 0) return null;
    return (
      <section className={`${styles.section} ${styles.lookbook}`}>
        <SectionHead title={named(section.settings.title, storeName)} />
        <ul className={styles.lookGrid}>
          {looks.map(look => (
            <li key={look.id} className={styles.look}>
              <div className={styles.lookMedia}>
                {/* eslint-disable-next-line @next/next/no-img-element -- store uploads, any host */}
                <img src={look.cover!} alt={look.title} loading="lazy" />
                {look.pieces.map((piece, i) => (
                  <Link
                    key={piece.href + i}
                    href={piece.href}
                    className={styles.lookPin}
                    style={{ left: `${piece.x * 100}%`, top: `${piece.y * 100}%` }}
                    aria-label={`${i + 1}: ${piece.name}`}>
                    {i + 1}
                  </Link>
                ))}
              </div>
              <h3 className={styles.lookTitle}>{look.title}</h3>
              <ol className={styles.lookPieces}>
                {look.pieces.map((piece, i) => (
                  <li key={piece.href + i}>
                    <Link href={piece.href}>{piece.name}</Link>
                  </li>
                ))}
              </ol>
            </li>
          ))}
        </ul>
      </section>
    );
  },

  promo_banner: (section, { storeName }) => (
    <section className={styles.promo}>
      <h2 className={styles.promoTitle}>{named(section.settings.title, storeName)}</h2>
      {section.settings.text && <p className={styles.promoText}>{named(section.settings.text, storeName)}</p>}
      <Link href={section.settings.link} className={styles.buttonInverse}>
        {section.settings.button_label}
      </Link>
    </section>
  ),

  testimonials: (section, { data }) => {
    const reviews = data.reviews.slice(0, section.settings.limit);
    if (reviews.length === 0) return null;
    return (
      <section className={`${styles.section} ${styles.testimonials}`}>
        <SectionHead title={section.settings.title} />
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
                {review.verified ? 'Verified buyer' : 'Customer'} ·{' '}
                <Link href={review.productHref}>{review.productName}</Link>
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
      <section className={styles.instagram}>
        <InstagramGlyph size={30} />
        <h2 className={styles.sectionTitle}>{section.settings.title}</h2>
        {section.settings.text && <p>{section.settings.text}</p>}
        <a href={url} target="_blank" rel="noopener noreferrer" className={styles.button}>
          {handle ? `Follow ${handle}` : 'Follow us'}
        </a>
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

  rich_text: (section, { description, storeName }) => {
    const text = section.settings.text || (section.settings.use_store_description ? description : null);
    if (!text && !section.settings.title) return null;
    return (
      <section className={`${styles.section} ${styles.richText}`}>
        {section.settings.title && <h2 className={styles.sectionTitle}>{named(section.settings.title, storeName)}</h2>}
        {text && <p>{named(text, storeName)}</p>}
      </section>
    );
  },

  marquee: (section, { storeName }) => {
    const text = named(section.settings.text, storeName);
    // The text a few times over, twice, so the loop never shows a gap; screen readers get it once (aria-label).
    const run = Array(4).fill(text).join('   ·   ');
    return (
      <section className={styles.marquee} aria-label={text}>
        <div className={styles.marqueeTrack} aria-hidden="true">
          <span>{run}</span>
          <span>{run}</span>
        </div>
      </section>
    );
  },

  stats: section => (
    <section className={styles.stats} aria-label="At a glance">
      <ul data-count={section.settings.items.length}>
        {section.settings.items.map(item => (
          <li key={item.value + item.label}>
            <span className={styles.statValue}>{item.value}</span>
            <span className={styles.statLabel}>{item.label}</span>
          </li>
        ))}
      </ul>
    </section>
  ),
};

function render(section: ThemeSection, ctx: Context): ReactNode {
  const draw = SECTIONS[section.type] as Renderer<typeof section.type>;
  return draw(section as never, ctx);
}

export default function ThemeHome({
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
  // Products may be the first thing on screen when there is no banner section.
  const eagerProducts = sections[0]?.type !== 'hero_slider';
  const ctx: Context = { storeName, description, site, data, eagerProducts };
  return (
    <div className={styles.home}>
      {/* The page's one h1 is the store's name; the fallback hero draws it visibly. */}
      {!(sections[0]?.type === 'hero_slider' && data.banners.length === 0) && <h1 className={styles.visuallyHidden}>{storeName}</h1>}
      {sections.map(section => (
        <div key={section.id} data-section={section.type}>
          {render(section, ctx)}
        </div>
      ))}
    </div>
  );
}
