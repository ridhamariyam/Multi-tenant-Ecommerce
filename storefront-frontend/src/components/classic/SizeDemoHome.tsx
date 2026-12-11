import Link from 'next/link';

import type { DemoBlock, DemoPicture } from '@/lib/storefront/sizeDemo';

import styles from './Classic.module.css';
import { CardRow, ProductRow } from './ClassicRow';
import DemoProductCard from './DemoProductCard';

/**
 * The size.co.uk homepage, block for block, from the local demo content
 * (lib/storefront/sizeDemo.ts). Same Classic styles as a real store's home.
 */

function Picture({ picture, eager = false }: { picture: DemoPicture; eager?: boolean }) {
  return (
    <picture>
      {picture.mobile && <source media="(max-width: 749px)" srcSet={picture.mobile} />}
      <img src={picture.src} alt={picture.alt} loading={eager ? 'eager' : 'lazy'} />
    </picture>
  );
}

function Block({ block, first }: { block: DemoBlock; first: boolean }) {
  switch (block.kind) {
    case 'hero_video':
      return (
        <section className={styles.heroStatic}>
          <Link href={block.href} className={styles.heroLink} aria-label={block.cta}>
            <video className={styles.heroVideo} autoPlay muted loop playsInline poster={block.poster} preload="auto">
              <source src={block.video} type="video/mp4" />
            </video>
            <span className={styles.heroCopy}>
              <span className={styles.pillLight}>{block.cta}</span>
            </span>
          </Link>
        </section>
      );
    case 'hero_image':
      return (
        <section className={styles.heroStatic}>
          <Link href={block.href} className={styles.heroLink}>
            <Picture picture={block.picture} eager={first} />
            <span className={styles.heroCopy}>
              <span className={styles.pillLight}>{block.cta}</span>
            </span>
          </Link>
        </section>
      );
    case 'cards':
      return (
        <CardRow title={block.title}>
          {block.cards.map(card => (
            <li key={card.image}>
              <Link href={card.href} className={`${styles.card} ${styles.cardPlain}`} aria-label={card.alt}>
                {/* eslint-disable-next-line @next/next/no-img-element -- local demo asset */}
                <img src={card.image} alt={card.alt} loading="lazy" />
              </Link>
            </li>
          ))}
        </CardRow>
      );
    case 'image_banner':
      return (
        <section className={styles.imageBanner}>
          {block.href ? (
            <Link href={block.href}>
              <Picture picture={block.picture} />
            </Link>
          ) : (
            <Picture picture={block.picture} />
          )}
        </section>
      );
    case 'text_banner': {
      // A typographic banner in the store's own colours (size.co.uk's delivery
      // and returns banners are mostly type on a colour block, too).
      const inner = (
        <div className={`${styles.textBanner} ${block.tone === 'dark' ? styles.textBannerDark : styles.textBannerLight}`}>
          <p className={styles.textBannerEyebrow}>{block.eyebrow}</p>
          <h2 className={styles.textBannerTitle}>{block.title}</h2>
          <p className={styles.textBannerText}>{block.text}</p>
          {block.cta && <span className={styles.textBannerCta}>{block.cta}</span>}
        </div>
      );
      return (
        <section className={`${styles.imageBanner} ${styles.textBannerSection}`}>
          {block.href ? (
            <Link href={block.href} className={styles.textBannerLink}>
              {inner}
            </Link>
          ) : (
            inner
          )}
        </section>
      );
    }
    case 'products':
      return (
        <ProductRow title={block.title} link={null} layout="carousel">
          {block.products.map((product, i) => (
            <li key={product.id}>
              <DemoProductCard product={product} eager={i < 4} />
            </li>
          ))}
        </ProductRow>
      );
    case 'banner_grid':
      return (
        <section className={styles.bannerGrid}>
          <ul className={`${styles.bannerList} ${block.columns === 2 ? styles.bannerList2 : ''}`}>
            {block.items.map(item => (
              <li key={item.title} className={styles.banner}>
                <Link href={item.href} className={styles.bannerMedia} tabIndex={-1} aria-hidden="true">
                  <Picture picture={item.picture} />
                </Link>
                <h3 className={styles.bannerTitle}>{item.title}</h3>
                <Link href={item.href} className={styles.pill} aria-label={`Shop Now, ${item.title}`}>
                  {item.cta}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      );
    case 'app_band':
      return (
        <section className={styles.band}>
          <div className={styles.bandInner}>
            <h2 className={styles.bandTitle}>{block.title}</h2>
            <div className={styles.badges}>
              {block.badges.map(badge => (
                <Link key={badge.alt} href={badge.href}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- local demo asset */}
                  <img src={badge.src} alt={badge.alt} />
                </Link>
              ))}
            </div>
          </div>
        </section>
      );
  }
}

export default function SizeDemoHome({ blocks, storeName }: { blocks: DemoBlock[]; storeName: string }) {
  return (
    <div className={styles.root}>
      <h1 className={styles.visuallyHidden}>{storeName}</h1>
      {blocks.map((block, i) => (
        <div key={i} data-section={block.kind}>
          <Block block={block} first={i === 0} />
        </div>
      ))}
    </div>
  );
}
