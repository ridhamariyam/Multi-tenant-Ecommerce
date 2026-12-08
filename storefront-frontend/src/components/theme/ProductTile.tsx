import Link from 'next/link';

import { STOREFRONT_CURRENCY } from '@/lib/currency';
import { formatMoney } from '@/lib/format';
import { mediaUrl } from '@/lib/media';
import type { ProductSummaryStorefront } from '@/types/catalogue';

import styles from './Theme.module.css';

/** One product in a home rail: picture, name, price; sale and sold-out tags. */
export default function ProductTile({ product, eager = false }: { product: ProductSummaryStorefront; eager?: boolean }) {
  const href = product.slug ? `/products/${encodeURIComponent(product.slug)}` : `/products/${product.id}`;
  const image = product.primary_image ? mediaUrl(product.primary_image.url) : null;
  const price = product.price_from ? formatMoney(product.price_from, STOREFRONT_CURRENCY) : null;
  const ranged = product.price_to && product.price_to !== product.price_from;

  return (
    <Link href={href} className={styles.tile}>
      <span className={styles.tileMedia}>
        {image ? (
          // eslint-disable-next-line @next/next/no-img-element -- store uploads, any host
          <img src={image} alt={product.primary_image?.alt_text || product.name} loading={eager ? 'eager' : 'lazy'} />
        ) : (
          <span className={styles.tilePlaceholder} aria-hidden="true">{product.name.slice(0, 1)}</span>
        )}
        {!product.in_stock ? (
          <span className={`${styles.tileTag} ${styles.tileTagMuted}`}>Sold out</span>
        ) : product.on_sale ? (
          <span className={styles.tileTag}>Sale</span>
        ) : null}
      </span>
      <span className={styles.tileName}>{product.name}</span>
      {price && (
        <span className={styles.tilePrice}>
          {ranged ? 'From ' : ''}
          {price}
        </span>
      )}
    </Link>
  );
}
