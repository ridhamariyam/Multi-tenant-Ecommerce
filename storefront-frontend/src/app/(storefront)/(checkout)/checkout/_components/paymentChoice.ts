import type { BrandView } from '@/context/BrandContext';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';
import type { PaymentMethod } from '@/types/orders';

/** Every store but the demo: its checkout shows only what is true of that shop. The demo stays as it always was. */
export const isClientStore = (slug: string) => !!slug && slug !== DEMO_STORE_SLUG;

/** The method checkout starts on: a client store's first way of being paid (online before cash); else `fallback`. */
export function firstMethod(brand: BrandView, fallback: PaymentMethod): PaymentMethod {
  if (!isClientStore(brand.slug)) return fallback;
  if (brand.onlinePayments) return 'UPI';
  return brand.cashOnDelivery ? 'CASH_ON_DELIVERY' : fallback;
}
