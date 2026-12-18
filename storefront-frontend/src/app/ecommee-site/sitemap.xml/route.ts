import { referralsOn, requireSiteHost } from '@/components/ecommee/site/data';
import { PAGES, SITE_URL } from '@/components/ecommee/site/site';

/** ecommee.online's sitemap: the website's own pages only (no stores, previews, dashboard or admin). */
export async function GET() {
  await requireSiteHost();
  const pages = (await referralsOn()) ? [...PAGES, { path: '/refer', priority: 0.5, changeFrequency: 'monthly' as const }] : PAGES;
  const body = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ...pages.map(
      p =>
        `<url><loc>${SITE_URL}${p.path === '/' ? '/' : p.path}</loc><changefreq>${p.changeFrequency}</changefreq><priority>${p.priority.toFixed(1)}</priority></url>`,
    ),
    '</urlset>',
  ].join('\n');
  return new Response(body, { headers: { 'Content-Type': 'application/xml; charset=utf-8', 'Cache-Control': 'public, max-age=3600' } });
}
