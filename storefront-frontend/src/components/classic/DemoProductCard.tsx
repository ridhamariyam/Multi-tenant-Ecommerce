'use client';

import Link from 'next/link';
import { useState } from 'react';

import type { DemoProduct } from '@/lib/storefront/sizeDemo';

import { HeartGlyph } from '../theme/icons';
import styles from './Classic.module.css';
import { EyeGlyph } from './glyphs';

/** A size.co.uk product card from the local demo: front photo, side view on hover. */
export default function DemoProductCard({ product, eager = false }: { product: DemoProduct; eager?: boolean }) {
  // Demo products aren't in the catalogue: the heart only toggles here.
  const [saved, setSaved] = useState(false);
  return (
    <div className={styles.product}>
      <button
        type="button"
        className={styles.productHeart}
        aria-pressed={saved}
        aria-label={saved ? `Remove ${product.name} from wishlist` : `Add ${product.name} to wishlist`}
        onClick={() => setSaved(v => !v)}>
        <HeartGlyph size={18} />
      </button>
      <Link href={product.href} className={styles.productLink}>
        <span className={styles.productMedia}>
          {/* eslint-disable-next-line @next/next/no-img-element -- local demo asset */}
          <img src={product.image} alt={product.name} loading={eager ? 'eager' : 'lazy'} />
          {/* eslint-disable-next-line @next/next/no-img-element -- local demo asset */}
          <img src={product.hover} alt="" aria-hidden="true" className={styles.productHover} loading="lazy" />
          {product.badge && <span className={styles.productBadge}>{product.badge}</span>}
          <span className={styles.quickView} aria-hidden="true">
            Quick View <EyeGlyph />
          </span>
        </span>
        <span className={styles.productText}>
          <span className={styles.productBrand}>{product.brand}</span>
          <span className={styles.productName}>{product.name}</span>
          <span className={styles.productPrice}>{product.price}</span>
        </span>
      </Link>
      {/* Colourway swatches (front and side photo, as on Size). */}
      <span className={styles.swatches} aria-hidden="true">
        {[product.image, product.hover].map((src, i) => (
          // eslint-disable-next-line @next/next/no-img-element -- local demo asset
          <img key={src} src={src} alt="" loading="lazy" data-active={i === 0} />
        ))}
      </span>
    </div>
  );
}
