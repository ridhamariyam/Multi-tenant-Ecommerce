'use client';

import Image from 'next/image';
import Link from 'next/link';
import { useCallback, useState } from 'react';
import { toast } from 'react-toastify';

import QuickAddSheet from '@/app/(storefront)/(shop)/collections/_components/QuickAddSheet';
import { HeartIcon } from '@/app/(storefront)/(home)/home/_components/luxe/Icons';
import { useWishlist } from '@/context/WishlistContext';
import { STOREFRONT_CURRENCY } from '@/lib/currency';
import { formatMoney, formatPriceRange } from '@/lib/format';
import { mediaUrl } from '@/lib/media';
import type { WishlistItem } from '@/types/cart';
import type { ProductSummaryStorefront } from '@/types/catalogue';

import styles from './Street.module.css';

export interface StreetProductCardProps {
  product: ProductSummaryStorefront;
  /** Variant colour names, painted as small swatches when known. */
  colors?: string[];
  priority?: boolean;
  /** Present on the wishlist page: removes this saved variant and shows its saved price. */
  wishlistItem?: Pick<WishlistItem, 'id' | 'variant_name' | 'unit_price'>;
  /** Image `sizes` hint; carousels show fewer, larger cards than the grid. */
  sizes?: string;
}

const EyeIcon = () => (
  <svg width={15} height={15} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} aria-hidden="true">
    <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
    <circle cx="12" cy="12" r="3" />
  </svg>
);

/**
 * Street theme product card: packshot on a light grey tile with a boxed
 * status badge, heart top-right and a "Quick View" chip on hover; brand,
 * bold name and bold price (red while on sale) underneath.
 */
export default function StreetProductCard({
  product,
  colors = [],
  priority = false,
  wishlistItem,
  sizes = '(max-width: 640px) 50vw, (max-width: 1024px) 33vw, 25vw',
}: StreetProductCardProps) {
  const { isProductSaved, toggleProduct, removeItem, pending } = useWishlist();
  const [quickAddOpen, setQuickAddOpen] = useState(false);
  const closeQuickAdd = useCallback(() => setQuickAddOpen(false), []);

  const href = product.slug ? `/products/${encodeURIComponent(product.slug)}` : `/products/${product.id}`;
  const saved = isProductSaved(product.id);
  const price = wishlistItem
    ? formatMoney(String(wishlistItem.unit_price), STOREFRONT_CURRENCY)
    : formatPriceRange(product.price_from, product.price_to, STOREFRONT_CURRENCY);

  async function toggleWishlist() {
    if (pending) return;
    const wasSaved = saved;
    const error = wishlistItem ? await removeItem(wishlistItem.id) : await toggleProduct(product.id);
    if (error) toast.error(error);
    else if (wasSaved) toast.info('Removed from your wishlist');
    else toast.success('Added to your wishlist');
  }

  const badge = !product.in_stock
    ? { label: 'Sold Out', dark: true }
    : product.on_sale
      ? { label: 'Sale', dark: false }
      : product.is_featured
        ? { label: 'Bestseller', dark: false }
        : null;

  return (
    <article className={styles.card}>
      <div className={styles.cardMedia}>
        <Link href={href} className={styles.cardMediaLink} tabIndex={-1} aria-hidden="true">
          {product.primary_image ? (
            <Image
              src={mediaUrl(product.primary_image.url)}
              alt={product.primary_image.alt_text ?? product.name}
              fill
              priority={priority}
              sizes={sizes}
              className={styles.cardImage}
            />
          ) : (
            <span className={styles.cardEmpty}>No image yet</span>
          )}
        </Link>

        {badge && <span className={`${styles.cardBadge} ${badge.dark ? styles.cardBadgeDark : ''}`}>{badge.label}</span>}

        <button
          type="button"
          className={`${styles.cardWishlist} ${saved ? styles.cardWishlistActive : ''}`}
          onClick={toggleWishlist}
          disabled={pending}
          aria-pressed={saved}
          aria-label={saved ? `Remove ${product.name} from wishlist` : `Save ${product.name} to wishlist`}>
          <HeartIcon size={16} filled={saved} />
        </button>

        {product.in_stock && (
          <button
            type="button"
            className={styles.cardQuickView}
            onClick={() => setQuickAddOpen(true)}
            aria-haspopup="dialog"
            aria-expanded={quickAddOpen}
            aria-label={`Quick view ${product.name}`}>
            <EyeIcon />
            Quick View
          </button>
        )}

        {quickAddOpen && (
          <QuickAddSheet productId={product.id} productName={product.name} href={href} onClose={closeQuickAdd} />
        )}
      </div>

      <div className={styles.cardInfo}>
        {product.brand && <span className={styles.cardBrand}>{product.brand}</span>}
        <h3 className={styles.cardName}>
          <Link href={href}>{product.name}</Link>
        </h3>
        {wishlistItem && <p className={styles.cardVariant}>{wishlistItem.variant_name}</p>}
        <p className={`${styles.cardPrice} ${product.on_sale ? styles.cardPriceSale : ''}`}>
          {price || 'Price on request'}
        </p>
        {colors.length > 0 && (
          <ul className={styles.cardSwatches} aria-label="Available colours">
            {colors.slice(0, 4).map(color => (
              <li key={color} className={styles.cardSwatch} style={{ backgroundColor: color.toLowerCase() }} title={color}>
                <span className={styles.visuallyHidden}>{color}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </article>
  );
}
