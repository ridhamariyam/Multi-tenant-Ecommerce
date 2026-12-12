import Link from 'next/link';

import type { DemoBlock } from '@/lib/storefront/sizeDemo';
import type { ProductSummaryStorefront } from '@/types/catalogue';

import { AppBand, BannerGrid, BrandWall, Campaign, ImageBanner, Picture, TextBanner, Tiles } from './home/Blocks';
import { CardsCarousel, ProductsCarousel } from './home/Carousels';
import { Hero } from './home/Hero';
import styles from './home/Home.module.css';
import { DemoProductCard, StoreProductCard } from './home/ProductCards';

/** The store's own products, for store_products blocks. */
export interface DemoStoreProducts {
  newest: ProductSummaryStorefront[];
  featured: ProductSummaryStorefront[];
}

/**
 * The size.co.uk homepage, block for block, from local demo content
 * (lib/storefront/sizeDemo.ts and slydDemo.ts), drawn with the Classic home
 * components (components/classic/home/).
 */

function Block({
  block,
  next,
  first,
  products,
}: {
  block: DemoBlock;
  next: DemoBlock | undefined;
  first: boolean;
  products: DemoStoreProducts;
}) {
  switch (block.kind) {
    case 'hero_slides':
      return (
        <Hero
          autoplay
          slides={block.slides.map((slide, i) => ({
            media: <Picture src={slide.picture.src} mobile={slide.picture.mobile} alt={slide.picture.alt} eager={first && i === 0} />,
            href: slide.href,
            heading: slide.heading,
            text: slide.text,
            cta: slide.cta,
          }))}
        />
      );
    case 'store_products': {
      const list = products[block.source];
      if (list.length === 0) return null;
      return (
        <ProductsCarousel title={block.title} link={block.href}>
          {list.map((product, i) => (
            <li key={product.id}>
              <StoreProductCard product={product} eager={first && i < 4} />
            </li>
          ))}
        </ProductsCarousel>
      );
    }
    case 'tiles':
      return (
        <Tiles
          title={block.title}
          items={block.items.map(item => ({
            key: item.title,
            media: <Picture src={item.picture.src} mobile={item.picture.mobile} alt={item.picture.alt} />,
            title: item.title,
            href: item.href,
            cta: item.cta,
          }))}
        />
      );
    case 'brands':
      return <BrandWall title={block.title} text={block.text} brands={block.brands} />;
    case 'campaign':
      return (
        <Campaign
          eyebrow={block.eyebrow}
          title={block.title}
          text={block.text}
          media={<Picture src={block.picture.src} mobile={block.picture.mobile} alt={block.picture.alt} />}
          href={block.href}
          cta={block.cta}
        />
      );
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
    case 'hero_image':
      return (
        <Hero
          last={next?.kind === 'app_band' || !next}
          slides={[
            {
              media: <Picture src={block.picture.src} mobile={block.picture.mobile} alt={block.picture.alt} eager={first} />,
              href: block.href,
              cta: block.cta,
            },
          ]}
        />
      );
    case 'cards':
      return (
        <CardsCarousel label={block.title}>
          {block.cards.map(card => (
            <li key={card.image}>
              <Link href={card.href} className={`${styles.card} ${styles.cardBaked}`} aria-label={card.alt}>
                {/* eslint-disable-next-line @next/next/no-img-element -- local demo asset */}
                <img src={card.image} alt="" loading="lazy" />
              </Link>
            </li>
          ))}
        </CardsCarousel>
      );
    case 'image_banner':
      return (
        <ImageBanner
          href={block.href}
          spaced={next?.kind !== 'banner_grid'}
          picture={<Picture src={block.picture.src} mobile={block.picture.mobile} alt={block.picture.alt} eager={first} />}
        />
      );
    case 'text_banner':
      return <TextBanner tone={block.tone} eyebrow={block.eyebrow} title={block.title} text={block.text} href={block.href} cta={block.cta} />;
    case 'products':
      return (
        <ProductsCarousel title={block.title}>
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

const NO_PRODUCTS: DemoStoreProducts = { newest: [], featured: [] };

export default function SizeDemoHome({
  blocks,
  storeName,
  products = NO_PRODUCTS,
}: {
  blocks: DemoBlock[];
  storeName: string;
  products?: DemoStoreProducts;
}) {
  return (
    <div className={styles.root}>
      <h1 className={styles.srOnly}>{storeName}</h1>
      {blocks.map((block, i) => (
        <div key={i} data-section={block.kind}>
          <Block block={block} next={blocks[i + 1]} first={i === 0} products={products} />
        </div>
      ))}
    </div>
  );
}
