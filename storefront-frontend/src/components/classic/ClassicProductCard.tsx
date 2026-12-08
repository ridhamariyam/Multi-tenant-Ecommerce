'use client';

import Link from 'next/link';
import { toast } from 'react-toastify';

import { useWishlist } from '@/context/WishlistContext';
import { STOREFRONT_CURRENCY } from '@/lib/currency';
import { formatMoney } from '@/lib/format';
import { mediaUrl } from '@/lib/media';
import type { ProductSummaryStorefront } from '@/types/catalogue';

import { HeartGlyph } from '../theme/icons';
import styles from './Classic.module.css';
import { EyeGlyph } from './glyphs';

/**
 * Size's product card: picture (363:281), a badge top-left, the wishlist
 * heart top-right, "Quick View" on hover, then brand, name and price.
 */
export default function ClassicProductCard({ product, eager = false }: { product: ProductSummaryStorefront; eager?: boolean }) {
  const { isProductSaved, toggleProduct, pending } = useWishlist();
  const href = product.slug ? `/products/${encodeURIComponent(product.slug)}` : `/products/${product.id}`;
  const image = product.primary_image ? mediaUrl(product.primary_image.url) : null;
  const price = product.price_from ? formatMoney(product.price_from, STOREFRONT_CURRENCY) : null;
  const ranged = product.price_to && product.price_to !== product.price_from;
  const saved = isProductSaved(product.id);
  const badge = !product.in_stock ? 'Sold Out' : product.on_sale ? 'Sale' : product.is_featured ? 'Top Pick' : null;

  async function toggle() {
    if (pending) return;
    const error = await toggleProduct(product.id);
    if (error) toast.error(error);
    else toast.success(saved ? 'Removed from your wishlist' : 'Added to your wishlist');
  }

  return (
    <div className={styles.product}>
      <button
        type="button"
        className={styles.productHeart}
        aria-pressed={saved}
        aria-label={saved ? `Remove ${product.name} from wishlist` : `Add ${product.name} to wishlist`}
        onClick={toggle}>
        <HeartGlyph size={18} />
      </button>
      <Link href={href} className={styles.productLink}>
        <span className={styles.productMedia}>
          {image ? (
            // eslint-disable-next-line @next/next/no-img-element -- store uploads, any host
            <img src={image} alt={product.primary_image?.alt_text || product.name} loading={eager ? 'eager' : 'lazy'} />
          ) : (
            <span className={styles.productInitial} aria-hidden="true">{product.name.slice(0, 1)}</span>
          )}
          {badge && (
            <span className={`${styles.productBadge} ${badge === 'Sale' ? styles.productBadgeSale : ''}`}>{badge}</span>
          )}
          <span className={styles.quickView} aria-hidden="true">
            Quick View <EyeGlyph />
          </span>
        </span>
        <span className={styles.productText}>
          {product.brand && <span className={styles.productBrand}>{product.brand}</span>}
          <span className={styles.productName}>{product.name}</span>
          {price && (
            <span className={`${styles.productPrice} ${product.on_sale ? styles.productPriceSale : ''}`}>
              {ranged ? 'From ' : ''}
              {price}
            </span>
          )}
        </span>
      </Link>
    </div>
  );
}
