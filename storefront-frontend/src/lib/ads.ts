/**
 * Conversion events for a Pro store's Meta Pixel and Google Analytics (AdsTracking loads them).
 * A no-op when neither is on the page (Basic, or no IDs filled in), so callers need no plan check.
 *
 * Purchase is sent once per order on this browser: reloading or revisiting the
 * confirmation page does not count the sale again. The order number is also sent
 * as Meta's eventID and GA's transaction_id, which both use to drop repeats.
 */

export type AdsItem = { id: string; name?: string; price: number; quantity: number };
export type AdsEventName = 'view_item' | 'add_to_cart' | 'begin_checkout' | 'purchase';

const META: Record<AdsEventName, string> = {
  view_item: 'ViewContent',
  add_to_cart: 'AddToCart',
  begin_checkout: 'InitiateCheckout',
  purchase: 'Purchase',
};

type Fbq = (...args: unknown[]) => void;
type Gtag = (...args: unknown[]) => void;

export const amount = (value: string | number | null | undefined): number => {
  const n = typeof value === 'number' ? value : Number.parseFloat(value ?? '');
  return Number.isFinite(n) ? Math.round(n * 100) / 100 : 0;
};

function sentBefore(key: string): boolean {
  try {
    if (window.localStorage.getItem(key)) return true;
    window.localStorage.setItem(key, String(Date.now()));
  } catch {
    /* storage blocked: Meta's eventID and GA's transaction_id still drop repeats */
  }
  return false;
}

export function trackAds(
  event: AdsEventName,
  data: { value: number; currency: string; items: AdsItem[]; orderNumber?: string },
): boolean {
  if (typeof window === 'undefined') return false;
  const w = window as unknown as { fbq?: Fbq; gtag?: Gtag };
  if (!w.fbq && !w.gtag) return false;
  if (event === 'purchase') {
    if (!data.orderNumber || sentBefore(`ads:purchase:${data.orderNumber}`)) return false;
  }
  const value = amount(data.value);
  if (w.fbq) {
    const params = {
      value,
      currency: data.currency,
      content_type: 'product',
      content_ids: data.items.map(i => i.id),
      contents: data.items.map(i => ({ id: i.id, quantity: i.quantity, item_price: amount(i.price) })),
      num_items: data.items.reduce((n, i) => n + i.quantity, 0),
    };
    if (data.orderNumber) w.fbq('track', META[event], params, { eventID: `order-${data.orderNumber}` });
    else w.fbq('track', META[event], params);
  }
  if (w.gtag) {
    w.gtag('event', event, {
      value,
      currency: data.currency,
      ...(data.orderNumber ? { transaction_id: data.orderNumber } : {}),
      items: data.items.map(i => ({ item_id: i.id, item_name: i.name, price: amount(i.price), quantity: i.quantity })),
    });
  }
  return true;
}
