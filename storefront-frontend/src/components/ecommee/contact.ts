/** The Ecommee team: phone and WhatsApp. */
export const SALES_PHONE = '9037206737';
export const SALES_PHONE_LABEL = '+91 90372 06737';
export const SALES_TEL = `tel:+91${SALES_PHONE}`;
export const SALES_WHATSAPP = `https://wa.me/91${SALES_PHONE}`;

export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;

/** What a yearly plan saves against twelve monthly payments, in paise (0: nothing), from the prices themselves. */
export function yearlySaving(plan: { monthly_price: number; yearly_price: number }): number {
  if (plan.yearly_price <= 0 || plan.monthly_price <= 0) return 0;
  return Math.max(0, plan.monthly_price * 12 - plan.yearly_price);
}

/** "Save ₹689 a year", or "" when a year costs twelve months. */
export function savingLabel(plan: { monthly_price: number; yearly_price: number }): string {
  const saved = yearlySaving(plan);
  return saved > 0 ? `Save ${rupees(saved)} a year` : '';
}
