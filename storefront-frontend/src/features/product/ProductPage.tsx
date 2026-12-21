import Link from 'next/link';
import { notFound, permanentRedirect } from 'next/navigation';

import CollectionCard from '@/app/(storefront)/(shop)/collections/_components/CollectionCard';
import { collectionPath } from '@/app/(storefront)/(shop)/collections/_components/collectionQuery';
import ProductReviews from '@/elements/SingleProductPage/ProductReviews';
import ProductDetails from '@/elements/SingleProductPage/luxe/ProductDetails';
import ProductGallery from '@/elements/SingleProductPage/luxe/ProductGallery';
import { catalogueApi } from '@/lib/api/catalogue';
import { ApiError } from '@/lib/api/errors';
import { reviewApi } from '@/lib/api/reviews';
import { getCurrentUser } from '@/lib/auth/current-user';
import { categorySlug } from '@/lib/catalogue/slug';
import type { ProductStorefront } from '@/types/catalogue';

import { siteUrl } from '@/lib/seo';
import { brandName, getBrand, getStoreSite } from '@/lib/storefront/brand';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';

import { ProductJsonLd } from './productSeo';
import AdsEvent from '@/components/AdsEvent';
import { amount } from '@/lib/ads';
import { STOREFRONT_CURRENCY } from '@/lib/currency';

import homeStyles from '@/components/luxe/Home.module.css';
import styles from '@/elements/SingleProductPage/luxe/ProductDetails.module.css';

const RELATED_COUNT = 4;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const SingleProductPage = async ({
  params,
  searchParams,
}: {
  params: Promise<{ id?: string; slug?: string }>;
  searchParams?: Promise<{ variant?: string }>;
}) => {
  const { id, slug } = await params;
  const { variant } = (await searchParams) ?? {};
  const productKey = id ?? slug;
  if (!productKey) notFound();

  let product: ProductStorefront;

  try {
    // Cart lines, wishlist items and orders only know the product id, so
    // /products/<id> is accepted too and sent on to the slug URL below.
    product = slug && !UUID.test(slug) ? await catalogueApi.getProductBySlug(slug) : await catalogueApi.getProduct(productKey);
  } catch (error) {
    // A malformed id can never match a product, so it is a 404 rather than a crash.
    if (error instanceof ApiError && (error.isNotFound || error.code === 'VALIDATION_ERROR')) notFound();
    throw error;
  }

  if (product.slug && productKey !== product.slug) {
    const query = variant ? `?variant=${encodeURIComponent(variant)}` : '';
    permanentRedirect(`/products/${encodeURIComponent(product.slug)}${query}`);
  }

  /* A product with no reviews still renders, with an empty star row, and
     "you might also like" falls back to nothing rather than to filler. */
  const [summary, related, reviews, user, storeName, brand] = await Promise.all([
    reviewApi.summary(product.id).catch(() => null),
    catalogueApi
      .listProducts({ category_id: product.category.id, page_size: RELATED_COUNT + 1 })
      .then(page => page.items.filter(item => item.id !== product.id).slice(0, RELATED_COUNT))
      .catch(() => []),
    reviewApi
      .listForProduct(product.id, { page_size: 20 })
      .then(page => page.items)
      .catch(() => []),
    getCurrentUser().catch(() => null),
    brandName(),
    getBrand(),
  ]);
  const features = brand?.features;

  const sorted = [...product.images].sort(
    (a, b) => Number(b.is_primary) - Number(a.is_primary) || a.sort_order - b.sort_order,
  );
  // Photos within the plan's limit (Basic 3, Pro 6); every photo when there is none.
  const images = features?.photoLimit ? sorted.slice(0, features.photoLimit) : sorted;
  // The plan's "Order on WhatsApp" switch; and any client store that takes no online payment yet, since
  // WhatsApp is then the only way to order (the store's number from its settings). Neither while
  // ordering on WhatsApp is switched off for the platform.
  const site = await getStoreSite().catch(() => null);
  const whatsapp = !features?.whatsappOrdering
    ? null
    : features.whatsappOrderButton && features.whatsappNumber
      ? features.whatsappNumber
      : brand && brand.slug !== DEMO_STORE_SLUG && !brand.onlinePayments && site?.whatsapp
        ? site.whatsapp
        : null;

  return (
    <div className={homeStyles.page}>
      <ProductJsonLd product={product} summary={summary} storeName={storeName} />
      <AdsEvent
        event="view_item"
        value={amount(product.price_from ?? product.variants[0]?.price)}
        currency={STOREFRONT_CURRENCY}
        items={[{ id: product.id, name: product.name, price: amount(product.price_from ?? product.variants[0]?.price), quantity: 1 }]}
      />
      <div className={homeStyles.container}>
        <nav className={styles.crumb} aria-label="Breadcrumb">
          <Link href="/">Home</Link>
          <span aria-hidden="true">/</span>
          <Link href={collectionPath(categorySlug(product.category.name))}>
            {product.category.name}
          </Link>
          <span aria-hidden="true">/</span>
          <span aria-current="page">{product.name}</span>
        </nav>

        <div className={styles.layout}>
          <div className={styles.galleryColumn}>
            <ProductGallery images={images} productName={product.name} />
          </div>
          <div className={styles.detailsColumn}>
            <ProductDetails
              product={product}
              initialVariantId={variant}
              whatsapp={whatsapp ? { number: whatsapp, url: `${await siteUrl()}/products/${product.slug}` } : null}
            />
          </div>
        </div>
      </div>

      {related.length > 0 && (
        <section className={`${homeStyles.container} ${styles.related}`} aria-labelledby="related-title">
          <h2 id="related-title" className={styles.relatedTitle}>
            We think you&apos;d like
          </h2>
          <div className={styles.relatedGrid}>
            {related.map(item => (
              <CollectionCard key={item.id} product={item} colors={[]} />
            ))}
          </div>
        </section>
      )}

      <ProductReviews productId={product.id} productName={product.name} reviews={reviews} summary={summary} currentUserId={user?.id ?? null} />
    </div>
  );
};

export default SingleProductPage;
