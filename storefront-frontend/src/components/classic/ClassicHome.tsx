import Link from 'next/link';
import type { ReactNode } from 'react';

import type { StoreSite } from '@/lib/storefront/brand';
import type { HomeData } from '@/lib/storefront/home';
import type { ThemeDocument, ThemeSection } from '@/types/theme';

import { InstagramGlyph, StarGlyph, TrustGlyph } from '../theme/icons';
import HeroMedia from '../theme/HeroMedia';
import { BannerGrid } from './home/Blocks';
import { CardsCarousel, ProductsCarousel } from './home/Carousels';
import { Hero } from './home/Hero';
import styles from './home/Home.module.css';
import { StoreProductCard } from './home/ProductCards';

/**
 * The Classic template's home page: the size.co.uk homepage (rebuilt
 * 2026-12-11) on the same theme sections as every template, so the theme
 * editor, history and plans work unchanged. How each section type is drawn:
 *
 *   hero_slider    → full-bleed hero, white "Shop Now" pill bottom-left
 *   category_grid  → content cards: portrait tiles in a looping row
 *   product_rail   → products carousel (or a 4-up grid)
 *   promo_banner   → contained strip in the accent colour
 *   lookbook       → banner grid: pictures, light heading, outline pill
 *   instagram      → the call-out band above the footer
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
  last: boolean;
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
  hero_slider: (section, { data, storeName, site, description, last }) => {
    if (data.banners.length === 0) {
      return (
        <section className={styles.heroEmpty}>
          <h1 className={styles.heroHeading}>{storeName}</h1>
          {(site.tagline || description) && <p className={styles.heroText}>{site.tagline || description}</p>}
          <Link href="/products" className={`${styles.pill} ${styles.pillLight}`}>
            <span>{section.settings.button_label}</span>
          </Link>
        </section>
      );
    }
    return (
      <Hero
        autoplay={section.settings.autoplay}
        tall={section.settings.height === 'tall'}
        last={last}
        slides={data.banners.map((banner, i) => ({
          media: <HeroMedia banner={banner} eager={i === 0} />,
          href: banner.link,
          heading: banner.heading,
          text: banner.text,
          cta: banner.link ? banner.cta || section.settings.button_label : null,
        }))}
      />
    );
  },

  category_grid: (section, { data }) => {
    const categories = data.categories.slice(0, section.settings.limit);
    if (categories.length === 0) return null;
    return (
      <CardsCarousel label={section.settings.title}>
        {categories.map(category => (
          <li key={category.id}>
            <Link href={category.href} className={styles.card}>
              {category.image ? (
                // eslint-disable-next-line @next/next/no-img-element -- store uploads, any host
                <img src={category.image} alt="" loading="lazy" />
              ) : (
                <span className={styles.cardInitial} aria-hidden="true">
                  {category.name.slice(0, 1)}
                </span>
              )}
              <span className={styles.cardLabel}>{category.name}</span>
            </Link>
          </li>
        ))}
      </CardsCarousel>
    );
  },

  product_rail: (section, { data, eagerProducts }) => {
    const { title, source, layout, limit, link } = section.settings;
    const products = (source === 'featured' ? data.featured : data.newest).slice(0, limit);
    if (products.length === 0) return null;
    return (
      <ProductsCarousel title={title} link={link} layout={layout}>
        {products.map((product, i) => (
          <li key={product.id}>
            <StoreProductCard product={product} eager={eagerProducts && i < 4} />
          </li>
        ))}
      </ProductsCarousel>
    );
  },

  promo_banner: (section, { storeName }) => (
    <section className={`${styles.row} ${styles.promo}`}>
      <div className={styles.promoBox}>
        <div>
          <h2 className={styles.promoTitle}>{named(section.settings.title, storeName)}</h2>
          {section.settings.text && <p className={styles.promoText}>{named(section.settings.text, storeName)}</p>}
        </div>
        <Link href={section.settings.link} className={styles.pill}>
          <span>{section.settings.button_label}</span>
        </Link>
      </div>
    </section>
  ),

  lookbook: (section, { data }) => {
    const looks = data.looks.filter(look => look.cover).slice(0, section.settings.limit);
    if (looks.length === 0) return null;
    return (
      <BannerGrid
        label={section.settings.title}
        columns={looks.length === 2 ? 2 : 3}
        items={looks.map(look => ({
          key: look.id,
          // eslint-disable-next-line @next/next/no-img-element -- store uploads, any host
          media: <img src={look.cover!} alt={look.title} loading="lazy" />,
          overlay: look.pieces.map((piece, i) => (
            <Link
              key={piece.href + i}
              href={piece.href}
              className={styles.pin}
              // Pin positions are per-look data, not styling.
              style={{ left: `${piece.x * 100}%`, top: `${piece.y * 100}%` }}
              aria-label={`${i + 1}: ${piece.name}`}>
              {i + 1}
            </Link>
          )),
          title: look.title,
          text: look.description,
          href: look.pieces[0]?.href ?? '/products',
          cta: 'Shop Now',
        }))}
      />
    );
  },

  testimonials: (section, { data }) => {
    const reviews = data.reviews.slice(0, section.settings.limit);
    if (reviews.length === 0) return null;
    return (
      <section className={`${styles.row} ${styles.plain}`}>
        <h2 className={`${styles.heading} ${styles.plainHead}`}>{section.settings.title}</h2>
        <ul className={styles.quotes}>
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
      <section className={styles.app}>
        <div>
          <h2 className={styles.appTitle}>{section.settings.title}</h2>
          {section.settings.text && <p className={styles.appText}>{section.settings.text}</p>}
        </div>
        <a href={url} target="_blank" rel="noopener noreferrer" className={`${styles.pill} ${styles.appButton}`}>
          <InstagramGlyph size={18} />
          {handle ? `Follow ${handle}` : 'Follow us'}
        </a>
      </section>
    );
  },

  trust_badges: section => (
    <section className={`${styles.row} ${styles.trust}`} aria-label="Why shop with us">
      <ul className={styles.trustList}>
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
      <section className={`${styles.row} ${styles.plain}`}>
        {section.settings.title && <h2 className={`${styles.heading} ${styles.plainHead}`}>{section.settings.title}</h2>}
        {text && <p className={styles.richText}>{text}</p>}
      </section>
    );
  },

  // Sections of the newer templates; Classic's preset doesn't use them.
  marquee: () => null,
  stats: () => null,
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
  const fallbackHero = sections[0]?.type === 'hero_slider' && data.banners.length === 0;
  return (
    <div className={styles.root}>
      {!fallbackHero && <h1 className={styles.srOnly}>{storeName}</h1>}
      {sections.map((section, i) => {
        const next = sections[i + 1];
        const last = !next || next.type === 'instagram';
        return (
          <div key={section.id} data-section={section.type}>
            {render(section, { storeName, description, site, data, eagerProducts, last })}
          </div>
        );
      })}
    </div>
  );
}
