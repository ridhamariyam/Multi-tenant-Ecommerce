'use client';

import Link from 'next/link';
import { useState } from 'react';
import { toast } from 'react-toastify';

import { useBrand } from '@/context/BrandContext';
import { useWishlist } from '@/context/WishlistContext';
import { STOREFRONT_CURRENCY } from '@/lib/currency';
import { formatMoney } from '@/lib/format';
import { mediaUrl } from '@/lib/media';
import type { DemoProduct } from '@/lib/storefront/sizeDemo';
import type { ProductSummaryStorefront } from '@/types/catalogue';

import styles from './Home.module.css';
import { CardHeart, QuickViewEye } from './icons';

type StickerTone = 'new' | 'sale' | 'accent' | 'plain';

const STICKER: Record<StickerTone, string> = {
  new: styles.stickerNew,
  sale: styles.stickerSale,
  accent: styles.stickerAccent,
  plain: '',
};

interface CardView {
  href: string;
  name: string;
  brand: string | null;
  price: string | null;
  sale: boolean;
  image: string | null;
  imageAlt: string;
  hover: string | null;
  sticker: { label: string; tone: StickerTone } | null;
  swatches: string[];
  eager: boolean;
  saved: boolean;
  onToggleSaved: () => void;
}

/**
 * size.co.uk's product card: 363:281 picture on white (side view on hover,
 * desktop), sticker top-left (under the picture on phones), wishlist heart
 * top-right, "Quick View" sliding in bottom-right, then brand, name, price
 * and colourway swatches.
 */
function ProductCard(card: CardView) {
  const { customerAccounts } = useBrand();
  return (
    <div className={styles.product}>
      <div className={styles.productMedia}>
        <div className={styles.productPicture}>
          {card.image ? (
            // eslint-disable-next-line @next/next/no-img-element -- store uploads and demo assets, any host
            <img src={card.image} alt={card.imageAlt} loading={card.eager ? 'eager' : 'lazy'} />
          ) : (
            <span className={styles.productInitial} aria-hidden="true">
              {card.name.slice(0, 1)}
            </span>
          )}
          {card.hover && (
            // eslint-disable-next-line @next/next/no-img-element -- demo asset
            <img src={card.hover} alt="" aria-hidden="true" className={styles.productHover} loading="lazy" />
          )}
        </div>
        <Link href={card.href} className={styles.productLink} tabIndex={-1} aria-hidden="true" />
        {card.sticker && (
          <div className={styles.productStickers}>
            <span className={`${styles.sticker} ${STICKER[card.sticker.tone]}`}>{card.sticker.label}</span>
          </div>
        )}
        {customerAccounts && (
          <button
            type="button"
            className={styles.wishlist}
            aria-pressed={card.saved}
            aria-label={card.saved ? `Remove ${card.name} from wishlist` : `Add ${card.name} to wishlist`}
            onClick={card.onToggleSaved}>
            <CardHeart />
          </button>
        )}
        <span className={styles.quickView} aria-hidden="true">
          <QuickViewEye />
          Quick View
        </span>
      </div>
      <Link href={card.href} className={styles.productText}>
        {card.brand && <span className={styles.productBrand}>{card.brand}</span>}
        <span className={styles.productName}>{card.name}</span>
        {card.price && <span className={`${styles.productPrice} ${card.sale ? styles.productPriceSale : ''}`}>{card.price}</span>}
      </Link>
      {card.swatches.length > 0 && (
        <ul className={styles.swatches} aria-hidden="true">
          {card.swatches.map((src, i) => (
            <li key={src + i} className={styles.swatch} data-active={i === 0}>
              {/* eslint-disable-next-line @next/next/no-img-element -- demo asset */}
              <img src={src} alt="" loading="lazy" />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** A store's own product, wired to its wishlist. */
export function StoreProductCard({ product, eager = false }: { product: ProductSummaryStorefront; eager?: boolean }) {
  const { isProductSaved, toggleProduct, pending } = useWishlist();
  const saved = isProductSaved(product.id);
  const price = product.price_from ? formatMoney(product.price_from, STOREFRONT_CURRENCY) : null;
  const ranged = Boolean(product.price_to && product.price_to !== product.price_from);
  const sticker: CardView['sticker'] = !product.in_stock
    ? { label: 'Sold Out', tone: 'plain' }
    : product.on_sale
      ? { label: 'Sale', tone: 'sale' }
      : product.is_featured
        ? { label: 'Top Pick', tone: 'accent' }
        : null;

  async function toggle() {
    if (pending) return;
    const error = await toggleProduct(product.id);
    if (error) toast.error(error);
    else toast.success(saved ? 'Removed from your wishlist' : 'Added to your wishlist');
  }

  return (
    <ProductCard
      href={product.slug ? `/products/${encodeURIComponent(product.slug)}` : `/products/${product.id}`}
      name={product.name}
      brand={product.brand}
      price={price ? `${ranged ? 'From ' : ''}${price}` : null}
      sale={Boolean(product.on_sale)}
      image={product.primary_image ? mediaUrl(product.primary_image.url) : null}
      imageAlt={product.primary_image?.alt_text || product.name}
      hover={null}
      sticker={sticker}
      swatches={[]}
      eager={eager}
      saved={saved}
      onToggleSaved={toggle}
    />
  );
}

/** A demo product (not in the catalogue: the heart only toggles here). */
export function DemoProductCard({ product, eager = false }: { product: DemoProduct; eager?: boolean }) {
  const [saved, setSaved] = useState(false);
  return (
    <ProductCard
      href={product.href}
      name={product.name}
      brand={product.brand}
      price={product.price}
      sale={false}
      image={product.image}
      imageAlt={product.name}
      hover={product.hover}
      sticker={product.badge ? { label: product.badge, tone: product.badge === 'Exclusive' ? 'accent' : product.badge === 'Sale' ? 'sale' : 'new' } : null}
      swatches={product.swatches ?? [product.image, product.hover]}
      eager={eager}
      saved={saved}
      onToggleSaved={() => setSaved(v => !v)}
    />
  );
}
