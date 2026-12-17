/** The Ecommee team: phone and WhatsApp. */
export const SALES_PHONE = '9037206737';
export const SALES_PHONE_LABEL = '+91 90372 06737';
export const SALES_TEL = `tel:+91${SALES_PHONE}`;
export const SALES_WHATSAPP = `https://wa.me/91${SALES_PHONE}`;

export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;

/** "or ₹6,990 a year (2 months free). " The plans document keeps yearly at two months free. */
export function yearlyLine(plan: { monthly_price: number; yearly_price: number }): string {
  if (plan.yearly_price <= 0 || plan.monthly_price <= 0) return '';
  const free = Math.round(12 - plan.yearly_price / plan.monthly_price);
  const deal = free <= 0 ? '' : free === 1 ? ' (one month free)' : ` (${free} months free)`;
  return `or ${rupees(plan.yearly_price)} a year${deal}. `;
}
