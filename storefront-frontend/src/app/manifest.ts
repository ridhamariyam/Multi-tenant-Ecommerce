import type { MetadataRoute } from 'next';

import { siteDescription } from '@/lib/seo';
import { mediaUrl } from '@/lib/media';
import { FALLBACK_BRAND_NAME, getBrand } from '@/lib/storefront/brand';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';

export default async function manifest(): Promise<MetadataRoute.Manifest> {
  const found = await getBrand();
  const brand = found ?? { name: FALLBACK_BRAND_NAME, description: null, primaryColor: null };
  // A client store's own square icon (uploaded PNG) when it has one; the demo keeps the platform icon.
  const ownIcon = found && found.slug !== DEMO_STORE_SLUG ? mediaUrl(found.faviconUrl) : null;
  return {
    name: brand.name,
    short_name: brand.name,
    description: siteDescription(brand),
    start_url: '/',
    display: 'standalone',
    background_color: '#ffffff',
    theme_color: brand.primaryColor ?? '#ffffff',
    icons: ownIcon ? [{ src: ownIcon, sizes: 'any', type: 'image/png' }] : [{ src: '/icon.svg', sizes: 'any', type: 'image/svg+xml' }],
  };
}
