import Link from 'next/link';

import type { DemoBlock } from '@/lib/storefront/sizeDemo';

import { AppBand, BannerGrid, BrandsSection, GrainBanner, ImageBanner, InfoStrip, Picture, TextBanner } from './home/Blocks';
import { CardsCarousel, ProductsCarousel } from './home/Carousels';
import { Hero } from './home/Hero';
import styles from './home/Home.module.css';
import { DemoProductCard } from './home/ProductCards';

/**
 * The size.co.uk homepage, block for block, from local demo content
 * (lib/storefront/sizeDemo.ts and slydDemo.ts), drawn with the Classic home
 * components (components/classic/home/).
 */

function Block({ block, next, first }: { block: DemoBlock; next: DemoBlock | undefined; first: boolean }) {
  switch (block.kind) {
    case 'hero_video':
      return (
        <Hero
          last={next?.kind === 'app_band' || !next}
          slides={[
            {
              media: (
                <>
                  <Picture src={block.poster} mobile={block.mobile} alt="" eager={first} />
                  <video autoPlay muted loop playsInline poster={block.poster} preload={first ? 'auto' : 'metadata'} aria-hidden="true">
                    <source src={block.video} type="video/mp4" />
                  </video>
                </>
              ),
              href: block.href,
              cta: block.cta,
            },
          ]}
        />
      );
    case 'hero_image': {
      const pictures = Array.isArray(block.picture) ? block.picture : [block.picture];
      return (
        <Hero
          autoplay={pictures.length > 1}
          last={next?.kind === 'app_band' || !next}
          slides={pictures.map((picture, i) => ({
            media: <Picture src={picture.src} mobile={picture.mobile} alt={picture.alt} eager={first && i === 0} />,
            href: block.href,
            cta: block.cta,
            heading: block.heading,
            text: block.text,
          }))}
        />
      );
    }
    case 'cards':
      return (
        <CardsCarousel label={block.title}>
          {block.cards.map(card => (
            <li key={card.image ?? `${card.href}-${card.label}`}>
              {card.image ? (
                <Link href={card.href} className={card.label ? styles.card : `${styles.card} ${styles.cardBaked}`} aria-label={card.alt}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- local demo asset or store upload */}
                  <img src={card.image} alt="" loading="lazy" />
                  {card.label && <span className={styles.cardLabel}>{card.label}</span>}
                </Link>
              ) : (
                <Link href={card.href} className={`${styles.card} ${styles.cardText}`} aria-label={card.alt}>
                  <span className={styles.cardTextLabel}>{card.label}</span>
                </Link>
              )}
            </li>
          ))}
        </CardsCarousel>
      );
    case 'image_banner':
      return (
        <ImageBanner
          href={block.href}
          spaced={next?.kind !== 'banner_grid'}
          maxWidth={block.maxWidth}
          cta={block.cta}
          ctaOver={block.ctaOver}
          band={block.band}
          picture={<Picture src={block.picture.src} mobile={block.picture.mobile} alt={block.picture.alt} eager={first} />}
        />
      );
    case 'brands':
      return <BrandsSection eyebrow={block.eyebrow} title={block.title} text={block.text} brands={block.brands} />;
    case 'grain_banner':
      return <GrainBanner background={block.background} title={block.title} text={block.text} href={block.href} />;
    case 'info_strip':
      return <InfoStrip title={block.title} text={block.text} columns={block.columns} href={block.href} />;
    case 'text_banner':
      return <TextBanner tone={block.tone} eyebrow={block.eyebrow} title={block.title} text={block.text} href={block.href} cta={block.cta} />;
    case 'products':
      return (
        <ProductsCarousel title={block.title} link={block.link}>
          {block.products.map((product, i) => (
            <li key={product.id}>
              <DemoProductCard product={product} eager={first && i < 4} />
            </li>
          ))}
        </ProductsCarousel>
      );
    case 'banner_grid':
      return (
        <BannerGrid
          columns={block.columns}
          items={block.items.map(item => ({
            key: item.title,
            media: <Picture src={item.picture.src} mobile={item.picture.mobile} alt={item.picture.alt} />,
            title: item.title,
            href: item.href,
            cta: item.cta,
          }))}
        />
      );
    case 'app_band':
      return <AppBand title={block.title} badges={block.badges} />;
  }
}

export default function SizeDemoHome({ blocks, storeName }: { blocks: DemoBlock[]; storeName: string }) {
  return (
    <div className={styles.root}>
      <h1 className={styles.srOnly}>{storeName}</h1>
      {blocks.map((block, i) => (
        <div key={i} data-section={block.kind}>
          <Block block={block} next={blocks[i + 1]} first={i === 0} />
        </div>
      ))}
    </div>
  );
}
