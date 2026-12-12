/** Pro is set up with you by phone: details and templates. */
export const SALES_PHONE = '9037206737';
export const SALES_PHONE_LABEL = '+91 90372 06737';
export const SALES_TEL = `tel:+91${SALES_PHONE}`;
export const SALES_WHATSAPP = `https://wa.me/91${SALES_PHONE}`;

export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;

// The December 2026 offer: a year costs ten months (two months free) until midnight, 1 Jan 2027 (India).
// After that the server sets yearly back to eleven months (backend app/subscriptions/yearly_offer.py).
const YEARLY_OFFER_ENDS = Date.UTC(2026, 11, 31, 18, 30);

/** "or ₹6,990 a year (2 months free till 31 Dec). " — the months free come from the prices themselves. */
export function yearlyLine(plan: { monthly_price: number; yearly_price: number }, now = Date.now()): string {
  if (plan.yearly_price <= 0 || plan.monthly_price <= 0) return '';
  const free = Math.round(12 - plan.yearly_price / plan.monthly_price);
  const deal = free <= 0 ? '' : free === 1 ? ' (one month free)' : ` (${free} months free${now < YEARLY_OFFER_ENDS ? ' till 31 Dec' : ''})`;
  return `or ${rupees(plan.yearly_price)} a year${deal}. `;
}
