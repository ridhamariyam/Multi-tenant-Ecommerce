/**
 * The Ecommee website lives on the platform's own domain (ecommee.online).
 * Its pages are in app/ecommee-site; the middleware sends that domain's
 * requests there and leaves every store's domain exactly as it was.
 *
 * MARKETING_HOSTS (comma-separated) overrides the list. In development the
 * bare localhost is the platform domain too, as the API treats it.
 */
const DEFAULT_HOSTS = ['ecommee.online', 'www.ecommee.online'];

export const SITE_PREFIX = '/ecommee-site';

/** The button in a WhatsApp message: ecommee.online/w/<code> goes on to the shop's page. */
export const MESSAGE_LINK = /^\/w\/[A-Za-z0-9_-]{8,32}$/;

function hosts(): string[] {
  const configured = (process.env.MARKETING_HOSTS ?? '').split(',').map(h => h.trim().toLowerCase()).filter(Boolean);
  const list = configured.length ? configured : DEFAULT_HOSTS;
  return process.env.NODE_ENV === 'production' ? list : [...list, 'localhost', '127.0.0.1'];
}

/**
 * The platform's own account also has a store address (ecomme.ecommee.online), an empty
 * leftover shop nobody should land on: it sends visitors to the website instead.
 * RETIRED_STORE_HOSTS (comma-separated) overrides the list.
 */
export function retiredStoreRedirect(host: string | null | undefined): string | null {
  if (!host) return null;
  const name = host.split(',')[0].trim().toLowerCase().replace(/:\d+$/, '').replace(/\.$/, '');
  const configured = (process.env.RETIRED_STORE_HOSTS ?? '').split(',').map(h => h.trim().toLowerCase()).filter(Boolean);
  const retired = configured.length ? configured : ['ecomme.ecommee.online'];
  return retired.includes(name) ? `https://${hosts()[0]}` : null;
}

/** Whether a Host header value (port allowed) is the Ecommee website. */
export function isMarketingHost(host: string | null | undefined): boolean {
  if (!host) return false;
  const name = host.split(',')[0].trim().toLowerCase().replace(/:\d+$/, '').replace(/\.$/, '');
  return hosts().includes(name);
}

/** Paths the website answers itself (rewritten to app/ecommee-site). */
export const SITE_PAGES = new Set([
  '/',
  '/pricing',
  '/how-it-works',
  '/features',
  '/refer',
  '/demo',
  '/about',
  '/contact',
  '/privacy',
  '/terms',
  '/refund-policy',
  '/try',
]);

/** Its files at the domain's root, rewritten to the website's own. */
export const SITE_FILES: Record<string, string> = {
  '/sitemap.xml': `${SITE_PREFIX}/sitemap.xml`,
  '/robots.txt': `${SITE_PREFIX}/robots.txt`,
  '/manifest.webmanifest': `${SITE_PREFIX}/manifest.webmanifest`,
  '/icon.svg': '/ecommee/brand/favicon.svg',
  '/favicon.ico': '/ecommee/brand/favicon.ico',
  '/apple-touch-icon.png': '/ecommee/brand/apple-touch-icon.png',
};

/** Store-framework paths ecommee.online still serves as they are (the try-it builder,
 *  the API proxy, health check, sign-in and email links). Everything else is the website's. */
export function keepsStorePath(pathname: string): boolean {
  return ['/api/', '/healthz', '/store-preview', '/signin', '/reset-password', '/verify-email', '/unsubscribe'].some(
    prefix => pathname === prefix.replace(/\/$/, '') || pathname.startsWith(prefix.endsWith('/') ? prefix : `${prefix}/`),
  );
}

/** Store pages that used to show on ecommee.online, sent to the website's own page instead. */
export function siteRedirect(pathname: string): string | null {
  if (pathname === '/faq') return '/pricing#questions';
  if (pathname === '/policies/privacy') return '/privacy';
  if (pathname === '/policies/terms') return '/terms';
  if (pathname === '/policies/shipping-returns' || pathname === '/policies/refund') return '/refund-policy';
  if (pathname.startsWith('/policies/')) return '/terms';
  if (pathname === '/products' || pathname.startsWith('/products/') || pathname.startsWith('/collections/')) return '/features';
  if (pathname === '/search-result' || pathname === '/wishlist') return '/';
  return null;
}
