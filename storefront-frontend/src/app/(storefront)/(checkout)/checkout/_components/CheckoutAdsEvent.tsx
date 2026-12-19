'use client';

import AdsEvent from '@/components/AdsEvent';
import { useCart } from '@/context/CartContext';
import { amount } from '@/lib/ads';
import { STOREFRONT_CURRENCY } from '@/lib/currency';

/** "Began checkout" for a Pro store's ads, with what is in the cart. */
export default function CheckoutAdsEvent() {
  const { cart, items } = useCart();
  if (!items.length) return null;
  return (
    <AdsEvent
      event="begin_checkout"
      value={amount(cart.subtotal)}
      currency={STOREFRONT_CURRENCY}
      items={items.map(i => ({ id: i.product_id, name: i.product_name, price: amount(i.unit_price), quantity: i.quantity }))}
    />
  );
}
