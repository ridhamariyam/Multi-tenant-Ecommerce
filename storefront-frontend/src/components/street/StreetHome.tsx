import Image from 'next/image';
import Link from 'next/link';
import type { CSSProperties } from 'react';

import {
  ArrowRightIcon,
  BagIcon,
  HandshakeIcon,
  HeartIcon,
  TruckIcon,
} from '@/app/(storefront)/(home)/home/_components/luxe/Icons';
import layoutStyles from '@/app/(storefront)/StorefrontLayout.module.css';
import StorefrontShell from '@/components/StorefrontShell';
import LuxeFooter from '@/components/luxe/LuxeFooter';
import LuxeHeader from '@/components/luxe/LuxeHeader';
import MobileBottomNav from '@/components/luxe/MobileBottomNav';
import { STOREFRONT_CURRENCY } from '@/lib/currency';
import { formatPriceRange } from '@/lib/format';
import { mediaUrl } from '@/lib/media';
import type { UserProfile } from '@/types/auth';
import type { Cart, Wishlist } from '@/types/cart';
import type { ProductSummaryStorefront } from '@/types/catalogue';

import type { StreetHomeData } from './loadStreetHome';
import StreetCarousel from './StreetCarousel';
import StreetProductCard from './StreetProductCard';
import styles from './Street.module.css';

/** True of every store on the platform: checkout, guest orders, tracking and support. */
const SERVICES = [
  { title: 'Secure checkout', text: 'UPI, cards and net banking', href: '/products', icon: <BagIcon size={24} /> },
  { title: 'Track any order', text: 'Live status, no account needed', href: '/track-order', icon: <TruckIcon size={24} /> },
  { title: 'Save favourites', text: 'Build your wishlist', href: '/wishlist', icon: <HeartIcon size={24} /> },
  { title: 'Here to help', text: 'Questions on sizes or orders', href: '/contact', icon: <HandshakeIcon size={24} /> },
];

const CAROUSEL_SIZES = '(max-width: 640px) 62vw, (max-width: 1024px) 33vw, 25vw';

function productHref(product: ProductSummaryStorefront): string {
  return product.slug ? `/products/${encodeURIComponent(product.slug)}` : `/products/${product.id}`;
}

/** Scale the hero word so a long store name still fits on one or two lines. */
function heroSize(name: string): CSSProperties {
  const length = Math.max(name.trim().length, 4);
  return { '--hero-size': `min(220px, ${Math.round((150 / length) * 10) / 10}vw)` } as CSSProperties;
}

function sameProducts(a: ProductSummaryStorefront[], b: ProductSummaryStorefront[]): boolean {
  const ids = new Set(a.map(product => product.id));
  return b.length > 0 && b.every(product => ids.has(product.id));
}

/**
 * Street theme home (the Basic plan default): giant store-name hero with
 * category pills, featured and new-in carousels, a text banner, category
 * spotlight tiles, a three-up banner grid and one big featured product.
 * Everything comes from the store's own catalogue.
 */
export default function StreetHome({
  storeName,
  description,
  featured,
  data,
  user,
  cart,
  wishlist,
}: {
  storeName: string;
  description: string | null;
  featured: ProductSummaryStorefront[];
  data: StreetHomeData;
  user: UserProfile | null;
  cart: Cart;
  wishlist: Wishlist;
}) {
  const { categories, newest, trending, priceBands } = data;
  // The home endpoint sends no products for some stores (e.g. lookbook homes): use the catalogue's own.
  const featuredList = featured.length > 0 ? featured : data.featured;
  const showNewest = newest.length > 0 && !sameProducts(featuredList, newest);
  const pictured = [...featuredList, ...newest].filter(
    (product, index, all) => product.primary_image && all.findIndex(other => other.id === product.id) === index,
  );
  const banners = pictured.slice(0, 3);
  const spotlight = pictured[3] ?? pictured[0] ?? null;
  const spotlightCategory = spotlight ? (categories.find(category => category.id === spotlight.category_id) ?? null) : null;
  const spotlightPrice = spotlight
    ? formatPriceRange(spotlight.price_from, spotlight.price_to, STOREFRONT_CURRENCY)
    : '';
  // Three other pictured products for "Pair it with": other categories first, so it reads as an outfit.
  const others = [...pictured, ...trending].filter(
    (product, index, all) =>
      spotlight &&
      product.id !== spotlight.id &&
      product.primary_image &&
      all.findIndex(other => other.id === product.id) === index,
  );
  const pairWith = [
    ...others.filter(product => product.category_id !== spotlight?.category_id),
    ...others.filter(product => product.category_id === spotlight?.category_id),
  ].slice(0, 3);
  const spotCategories = categories.filter(category => category.imageUrl);
  const empty = featuredList.length === 0 && newest.length === 0;
  const note = description && description.length <= 140 ? description : null;

  return (
    <StorefrontShell user={user} cart={cart} wishlist={wishlist}>
      <div className={`page-wraper ${layoutStyles.shell}`}>
        <LuxeHeader />
        <main className={`${layoutStyles.content} ${styles.root} ${styles.home}`}>
          <section className={styles.hero} aria-label={storeName}>
            <div className={styles.heroInner}>
              <div className={styles.heroWords}>
                <h1 className={styles.heroTitle} style={heroSize(storeName)}>
                  {storeName}
                </h1>
                <div className={styles.heroSecond} aria-hidden="true">
                  <Link href="/products" className={styles.heroBubble} tabIndex={-1}>
                    <span>SHOP</span>
                    <span>ALL</span>
                  </Link>
                  <span>ONLINE</span>
                </div>
              </div>
              <nav className={styles.heroSide} aria-label="Shop by category">
                {categories.slice(0, 4).map(category => (
                  <Link key={category.href} href={category.href} className={styles.heroPill}>
                    {category.name}
                  </Link>
                ))}
                {priceBands[0] && (
                  <Link href={priceBands[0].href} className={styles.heroPill}>
                    {priceBands[0].label}
                  </Link>
                )}
                <Link href="/products?sort=newest" className={styles.heroPill}>
                  New In
                </Link>
                <Link href="/products" className={styles.heroPill}>
                  Shop All
                </Link>
              </nav>
            </div>
            {note && <p className={styles.heroNote}>{note}</p>}
          </section>

          {empty ? (
            <div className={`${styles.container} ${styles.empty}`}>
              <p>New products are on their way. Check back soon.</p>
            </div>
          ) : (
            <>
              <nav className={`${styles.container} ${styles.quickLinks}`} aria-label="Quick links">
                <span className={styles.quickLinksLabel}>Shop by</span>
                <ul>
                  <li>
                    <Link href="/products?sort=newest" className={`${styles.quickChip} ${styles.quickChipHot}`}>
                      New In
                    </Link>
                  </li>
                  <li>
                    <Link href="/products?sort=featured" className={styles.quickChip}>
                      Bestsellers
                    </Link>
                  </li>
                  {categories.map(category => (
                    <li key={category.href}>
                      <Link href={category.href} className={styles.quickChip}>
                        {category.name}
                      </Link>
                    </li>
                  ))}
                  {priceBands.map(band => (
                    <li key={band.href}>
                      <Link href={band.href} className={styles.quickChip}>
                        {band.label}
                      </Link>
                    </li>
                  ))}
                  <li>
                    <Link href="/products?sort=price_low" className={styles.quickChip}>
                      Lowest Price
                    </Link>
                  </li>
                  <li>
                    <Link href="/products" className={styles.quickChip}>
                      Shop All
                    </Link>
                  </li>
                </ul>
              </nav>

              {featuredList.length > 0 && (
                <StreetCarousel title="Featured" href="/products">
                  {featuredList.map((product, index) => (
                    <StreetProductCard key={product.id} product={product} priority={index < 4} sizes={CAROUSEL_SIZES} />
                  ))}
                </StreetCarousel>
              )}

              <div className={styles.container}>
                <Link href="/products?sort=newest" className={styles.textBanner}>
                  <p className={styles.textBannerTitle}>New In</p>
                  <p className={styles.textBannerSub}>The latest from {storeName}</p>
                </Link>
              </div>

              {spotCategories.length > 0 && (
                <StreetCarousel title="Spotlight Categories" variant="spot">
                  {spotCategories.map(category => (
                    <Link key={category.href} href={category.href} className={styles.spotCard}>
                      <span className={styles.spotMedia}>
                        <Image
                          src={mediaUrl(category.imageUrl ?? '')}
                          alt={category.imageAlt}
                          fill
                          sizes="(max-width: 640px) 45vw, (max-width: 1024px) 33vw, 20vw"
                          className={styles.spotImage}
                        />
                      </span>
                      <span className={styles.spotLabel}>{category.name}</span>
                    </Link>
                  ))}
                </StreetCarousel>
              )}

              {showNewest && (
                <StreetCarousel title="New In" href="/products?sort=newest">
                  {newest.map(product => (
                    <StreetProductCard key={product.id} product={product} sizes={CAROUSEL_SIZES} />
                  ))}
                </StreetCarousel>
              )}

              {banners.length >= 2 && (
                <div
                  className={`${styles.container} ${styles.bannerGrid} ${banners.length === 2 ? styles.bannerGridTwo : ''}`}>
                  {banners.map(product => (
                    <div key={product.id} className={styles.bannerCard}>
                      <Link href={productHref(product)} className={styles.bannerMedia} tabIndex={-1} aria-hidden="true">
                        <Image
                          src={mediaUrl(product.primary_image?.url ?? '')}
                          alt=""
                          fill
                          sizes="(max-width: 860px) 100vw, 33vw"
                          className={styles.bannerImage}
                        />
                      </Link>
                      <h2 className={styles.bannerTitle}>{product.name}</h2>
                      <Link href={productHref(product)} className={styles.pillButton}>
                        Shop Now
                      </Link>
                    </div>
                  ))}
                </div>
              )}

              {priceBands.length > 1 && (
                <section className={`${styles.container} ${styles.section}`} aria-label="Shop by price">
                  <div className={styles.sectionHead}>
                    <h2 className={styles.sectionTitle}>Shop by Price</h2>
                  </div>
                  <ul className={styles.priceGrid}>
                    {priceBands.map(band => (
                      <li key={band.href}>
                        <Link href={band.href} className={styles.priceTile}>
                          <span className={styles.priceTileLabel}>{band.label}</span>
                          <span className={styles.priceTileCount}>
                            {band.count} {band.count === 1 ? 'style' : 'styles'}
                          </span>
                          <span className={styles.priceTileArrow} aria-hidden="true">
                            <ArrowRightIcon size={18} />
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              )}

              {trending.length > 0 && (
                <section className={`${styles.container} ${styles.section}`} aria-label="Trending now">
                  <div className={styles.sectionHead}>
                    <h2 className={styles.sectionTitle}>Trending Now</h2>
                    <Link href="/products" className={styles.sectionLink}>
                      View all
                    </Link>
                  </div>
                  <div className={styles.trendingGrid}>
                    {trending.map(product => (
                      <StreetProductCard key={product.id} product={product} />
                    ))}
                  </div>
                </section>
              )}

              {spotlight?.primary_image && (
                <section className={styles.feature} aria-label={spotlight.name}>
                  <div className={`${styles.container} ${styles.featureInner}`}>
                    <div className={styles.featureText}>
                      <p className={styles.featureEyebrow}>
                        <span>Spotlight</span>
                        {spotlightCategory && <span className={styles.featureEyebrowMuted}>{spotlightCategory.name}</span>}
                      </p>
                      <h2 className={styles.featureTitle}>{spotlight.name}</h2>
                      {spotlight.short_description && (
                        <p className={styles.featureDesc}>{spotlight.short_description}</p>
                      )}
                      <div className={styles.featureMeta}>
                        {spotlightPrice && <span className={styles.featurePrice}>{spotlightPrice}</span>}
                        <span className={spotlight.in_stock ? styles.featureStock : styles.featureStockOut}>
                          {spotlight.in_stock ? 'In stock' : 'Sold out'}
                        </span>
                      </div>
                      <div className={styles.featureActions}>
                        <Link href={productHref(spotlight)} className={styles.featureCta}>
                          Shop Now
                          <ArrowRightIcon size={18} />
                        </Link>
                        <Link href={spotlightCategory?.href ?? '/products?sort=newest'} className={styles.featureLink}>
                          {spotlightCategory ? `More ${spotlightCategory.name}` : 'Shop new in'}
                        </Link>
                      </div>
                      {pairWith.length > 0 && (
                        <div className={styles.featurePairs}>
                          <div className={styles.featurePairsHead}>
                            <p className={styles.featurePairsTitle}>Complete the look</p>
                            <span className={styles.featurePairsCount}>
                              {pairWith.length} {pairWith.length === 1 ? 'piece' : 'pieces'}
                            </span>
                          </div>
                          <ul className={styles.featurePairList}>
                            {pairWith.map(product => (
                              <li key={product.id}>
                                <Link href={productHref(product)} className={styles.featurePair}>
                                  <span className={styles.featurePairMedia}>
                                    <Image
                                      src={mediaUrl(product.primary_image?.url ?? '')}
                                      alt={product.primary_image?.alt_text ?? product.name}
                                      fill
                                      sizes="(max-width: 640px) 30vw, 140px"
                                      className={styles.featurePairImage}
                                    />
                                  </span>
                                  <span className={styles.featurePairName}>{product.name}</span>
                                  <span className={styles.featurePairPrice}>
                                    {formatPriceRange(product.price_from, product.price_to, STOREFRONT_CURRENCY)}
                                  </span>
                                </Link>
                              </li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                    <Link href={productHref(spotlight)} className={styles.featureMedia} tabIndex={-1} aria-hidden="true">
                      <Image
                        src={mediaUrl(spotlight.primary_image.url)}
                        alt=""
                        fill
                        sizes="(max-width: 1024px) 100vw, 50vw"
                        className={styles.featureImage}
                      />
                    </Link>
                  </div>
                </section>
              )}

              <div className={`${styles.container} ${styles.moreRow}`}>
                <Link href="/products" className={`${styles.pillButton} ${styles.pillButtonDark}`}>
                  Shop all products
                </Link>
                <Link href="/products?sort=newest" className={styles.pillButton}>
                  Shop new in
                </Link>
              </div>

              <ul className={`${styles.container} ${styles.services}`} aria-label="Why shop with us">
                {SERVICES.map(service => (
                  <li key={service.title}>
                    <Link href={service.href} className={styles.serviceTile}>
                      <span className={styles.serviceIcon} aria-hidden="true">
                        {service.icon}
                      </span>
                      <span>
                        <strong>{service.title}</strong>
                        <span>{service.text}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          )}
          <MobileBottomNav />
        </main>
        <LuxeFooter />
      </div>
    </StorefrontShell>
  );
}
