/** The Ecommee team: phone and WhatsApp. */
export const SALES_PHONE = '9037206737';
export const SALES_PHONE_LABEL = '+91 90372 06737';
export const SALES_TEL = `tel:+91${SALES_PHONE}`;
export const SALES_WHATSAPP = `https://wa.me/91${SALES_PHONE}`;

export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;

/** Months free on a yearly plan, from the prices themselves (one: a year costs eleven months). */
export function monthsFree(plan: { monthly_price: number; yearly_price: number }): number {
  if (plan.yearly_price <= 0 || plan.monthly_price <= 0) return 0;
  return Math.max(0, Math.round(12 - plan.yearly_price / plan.monthly_price));
}

/** "1 month free", or "" when a year costs twelve months. There is no December offer any more. */
export function freeLabel(plan: { monthly_price: number; yearly_price: number }): string {
  const free = monthsFree(plan);
  if (free <= 0) return '';
  return free === 1 ? '1 month free' : `${free} months free`;
}
