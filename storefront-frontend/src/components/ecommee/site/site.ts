/**
 * The Ecommee website (ecommee.online): addresses, contact details and the
 * page list. Plain data, safe to import from server and client components.
 */

export const SITE_URL = 'https://ecommee.online';
export const SITE_NAME = 'Ecommee';

export const WHATSAPP_NUMBER = '919037206737';
export const WHATSAPP_LABEL = '+91 90372 06737';
/** A chat with the team, with a first line already typed. */
export function whatsappLink(text = 'Hi Ecommee, I would like an online store for my business.'): string {
  return `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(text)}`;
}
// CHECK: the public email address for the team.
export const TEAM_EMAIL = 'support.ecommee@gmail.com';

/** The demo store's shop page (its own products, prices in ₹). */
export const DEMO_SHOP_URL = 'https://demo.ecommee.online/products';

/** The marketing pages, in navigation order. /refer joins only when referrals are on. */
export const NAV = [
  { href: '/pricing', label: 'Pricing' },
  { href: '/how-it-works', label: 'How it works' },
  { href: '/features', label: 'Features' },
  { href: '/demo', label: 'Demo' },
  { href: '/about', label: 'About' },
  { href: '/contact', label: 'Contact' },
] as const;

export const LEGAL = [
  { href: '/privacy', label: 'Privacy policy' },
  { href: '/terms', label: 'Terms of service' },
  { href: '/refund-policy', label: 'Refund and cancellation' },
] as const;

/** Every indexable page, for the sitemap. /refer is added only when referrals are on. */
export const PAGES: { path: string; priority: number; changeFrequency: 'weekly' | 'monthly' | 'yearly' }[] = [
  { path: '/', priority: 1, changeFrequency: 'weekly' },
  { path: '/pricing', priority: 0.9, changeFrequency: 'weekly' },
  { path: '/how-it-works', priority: 0.8, changeFrequency: 'monthly' },
  { path: '/features', priority: 0.8, changeFrequency: 'monthly' },
  { path: '/demo', priority: 0.7, changeFrequency: 'monthly' },
  { path: '/about', priority: 0.6, changeFrequency: 'monthly' },
  { path: '/contact', priority: 0.6, changeFrequency: 'monthly' },
  { path: '/try', priority: 0.5, changeFrequency: 'monthly' },
  { path: '/privacy', priority: 0.2, changeFrequency: 'yearly' },
  { path: '/terms', priority: 0.2, changeFrequency: 'yearly' },
  { path: '/refund-policy', priority: 0.2, changeFrequency: 'yearly' },
];

/* Legal pages: the business named on the Razorpay merchant account. Set on the storefront
   service (Railway variables), no code change needed; a line whose value is not set is left out. */
export const LEGAL_LAST_UPDATED = '23 December 2026';

export type LegalEntity = { name?: string; address?: string; city?: string; grievanceOfficer?: string };

/** Read at request time, so a changed variable shows after a restart, not a rebuild. */
export function legalEntity(): LegalEntity {
  const read = (key: string) => process.env[key]?.trim() || undefined;
  return {
    name: read('ECOMMEE_LEGAL_NAME'),
    address: read('ECOMMEE_LEGAL_ADDRESS'),
    city: read('ECOMMEE_LEGAL_CITY'),
    grievanceOfficer: read('ECOMMEE_GRIEVANCE_OFFICER'),
  };
}

/** The browser-tab and home-screen icons. Browsers keep an icon for as long as its address
 *  stays the same, so raise the number whenever the icon files change. */
const ICON_VERSION = 2;
export const SITE_ICONS = {
  icon: [
    { url: `/favicon.ico?v=${ICON_VERSION}`, sizes: '48x48' },
    { url: `/icon.svg?v=${ICON_VERSION}`, type: 'image/svg+xml' },
  ],
  apple: [{ url: `/apple-touch-icon.png?v=${ICON_VERSION}`, sizes: '180x180' }],
};
