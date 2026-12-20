'use client';

import { useEffect, useMemo, useState } from 'react';

import CollectionCard from '@/app/(storefront)/(shop)/collections/_components/CollectionCard';
import homeStyles from '@/components/luxe/Home.module.css';
import pdpStyles from '@/elements/SingleProductPage/luxe/ProductDetails.module.css';
import { getCartDrawerContent } from '@/lib/cart/actions';
import type { CartItem } from '@/types/cart';
import type { ProductSummaryStorefront } from '@/types/catalogue';

/**
 * "You may also like" under the cart: in-stock products not already in the bag (the same picks as the bag drawer),
 * as the product page's cards. Shows nothing when there is nothing to suggest.
 */
export default function CartSuggestions({ items }: { items: CartItem[] }) {
  const [products, setProducts] = useState<ProductSummaryStorefront[]>([]);
  const productKey = useMemo(() => [...new Set(items.map(item => item.product_id))].sort().join(','), [items]);

  useEffect(() => {
    let cancelled = false;
    getCartDrawerContent(productKey ? productKey.split(',') : [], [])
      .then(result => {
        if (!cancelled) setProducts(result.recommendations);
      })
      .catch(() => {
        if (!cancelled) setProducts([]);
      });
    return () => {
      cancelled = true;
    };
  }, [productKey]);

  if (products.length === 0) return null;
  return (
    <section className={`${homeStyles.container} ${pdpStyles.related}`} aria-labelledby="cart-suggestions-title">
      <h2 id="cart-suggestions-title" className={pdpStyles.relatedTitle}>
        You may also like
      </h2>
      <div className={pdpStyles.relatedGrid}>
        {products.map(product => (
          <CollectionCard key={product.id} product={product} colors={[]} />
        ))}
      </div>
    </section>
  );
}
