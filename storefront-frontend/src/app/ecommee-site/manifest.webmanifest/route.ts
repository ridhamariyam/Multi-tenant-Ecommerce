import { requireSiteHost } from '@/components/ecommee/site/data';

/** The web app manifest for ecommee.online, with the Ecommee icon. */
export async function GET() {
  await requireSiteHost();
  const manifest = {
    name: 'Ecommee',
    short_name: 'Ecommee',
    description: 'Your own online store from ₹699 a month.',
    start_url: '/',
    display: 'standalone',
    background_color: '#ffffff',
    theme_color: '#001462',
    icons: [
      { src: '/ecommee/brand/icon-192.png', sizes: '192x192', type: 'image/png' },
      { src: '/ecommee/brand/icon-512.png', sizes: '512x512', type: 'image/png' },
      { src: '/ecommee/brand/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
      { src: '/ecommee/brand/favicon.svg', sizes: 'any', type: 'image/svg+xml' },
    ],
  };
  return Response.json(manifest, { headers: { 'Content-Type': 'application/manifest+json', 'Cache-Control': 'public, max-age=3600' } });
}
