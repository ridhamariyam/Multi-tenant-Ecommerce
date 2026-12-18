import { requireSiteHost } from '@/components/ecommee/site/data';
import { SITE_URL } from '@/components/ecommee/site/site';

/** ecommee.online's robots.txt. Stores have their own, on their own domains. */
export async function GET() {
  await requireSiteHost();
  const body = [
    'User-agent: *',
    'Allow: /',
    'Disallow: /api/',
    'Disallow: /account',
    'Disallow: /cart',
    'Disallow: /checkout',
    'Disallow: /order-confirmation',
    'Disallow: /track-order',
    'Disallow: /signin',
    'Disallow: /store-preview',
    'Disallow: /*?preview=',
    'Disallow: /*?signin=',
    '',
    `Sitemap: ${SITE_URL}/sitemap.xml`,
    '',
  ].join('\n');
  return new Response(body, { headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'public, max-age=3600' } });
}
