/** The Ecommee team: phone and WhatsApp. */
export const SALES_PHONE = '9037206737';
export const SALES_PHONE_LABEL = '+91 90372 06737';
export const SALES_TEL = `tel:+91${SALES_PHONE}`;
export const SALES_WHATSAPP = `https://wa.me/91${SALES_PHONE}`;

export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;

// The New Year offer: a year costs ten months (two months free) until midnight, 1 Jan 2027 (India).
// After that the server sets yearly to eleven months, one month free (backend app/subscriptions/yearly_offer.py).
export const YEARLY_OFFER_ENDS = Date.UTC(2026, 11, 31, 18, 30);

/** Months free on a yearly plan, from the prices themselves (2 during the offer, then 1). */
export function monthsFree(plan: { monthly_price: number; yearly_price: number }): number {
  if (plan.yearly_price <= 0 || plan.monthly_price <= 0) return 0;
  return Math.max(0, Math.round(12 - plan.yearly_price / plan.monthly_price));
}

/** "2 months free till 31 Dec", "1 month free", or "" when a year costs twelve months. */
export function freeLabel(plan: { monthly_price: number; yearly_price: number }, now = Date.now()): string {
  const free = monthsFree(plan);
  if (free <= 0) return '';
  const words = free === 1 ? '1 month free' : `${free} months free`;
  return free >= 2 && now < YEARLY_OFFER_ENDS ? `${words} till 31 Dec` : words;
}
