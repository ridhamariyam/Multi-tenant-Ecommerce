/** Pro is set up with you by phone: details and templates. */
export const SALES_PHONE = '9037206737';
export const SALES_PHONE_LABEL = '+91 90372 06737';
export const SALES_TEL = `tel:+91${SALES_PHONE}`;
export const SALES_WHATSAPP = `https://wa.me/91${SALES_PHONE}`;

export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`;
