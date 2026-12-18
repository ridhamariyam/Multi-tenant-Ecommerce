import type { Metadata } from 'next';

import { SITE_NAME, SITE_URL } from './site';

/**
 * Metadata for one Ecommee page: its own title (no store-name suffix: the
 * root layout's "| <brand>" template is bypassed with `absolute`), description,
 * canonical URL and a share card drawn for the page (/og/<card>).
 */
export function pageMeta({
  title,
  description,
  path,
  card,
}: Readonly<{ title: string; description: string; path: string; card: string }>): Metadata {
  const url = `${SITE_URL}${path === '/' ? '' : path}`;
  const image = { url: `${SITE_URL}/og/${card}`, width: 1200, height: 630, alt: title };
  return {
    metadataBase: new URL(SITE_URL),
    title: { absolute: title },
    description,
    applicationName: SITE_NAME,
    alternates: { canonical: url },
    robots: { index: true, follow: true, 'max-image-preview': 'large' },
    openGraph: { type: 'website', siteName: SITE_NAME, locale: 'en_IN', url, title, description, images: [image] },
    twitter: { card: 'summary_large_image', title, description, images: [image.url] },
    icons: {
      icon: [
        { url: '/favicon.ico', sizes: '48x48' },
        { url: '/icon.svg', type: 'image/svg+xml' },
      ],
      apple: [{ url: '/apple-touch-icon.png', sizes: '180x180' }],
    },
    manifest: '/manifest.webmanifest',
  };
}
