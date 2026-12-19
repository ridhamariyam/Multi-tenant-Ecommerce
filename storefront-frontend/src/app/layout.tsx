import './globals.css';

import type { Metadata, Viewport } from 'next';
import type { ReactNode } from 'react';

import AdsTracking from '@/components/AdsTracking';
import StorePaused from '@/components/StorePaused';
import { BrandProvider } from '@/context/BrandContext';
import { mediaUrl } from '@/lib/media';
import { DEFAULT_OG_IMAGE, NO_INDEX, siteDescription, siteUrl } from '@/lib/seo';
import { FALLBACK_BRAND_NAME, getStoreSite, getStorefront } from '@/lib/storefront/brand';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';
import { getNavCategories } from '@/lib/storefront/nav';
import { themeStyle } from '@/lib/storefront/theme';

/**
 * Site-wide defaults for whichever brand this domain serves. A page sets
 * just `title: 'About'` and gets "About | <brand>"; Open Graph and Twitter
 * cards inherit the rest. No canonical here: it would be inherited by every
 * page and point them all at the home page. Pages that need one set it.
 */
export async function generateMetadata(): Promise<Metadata> {
  const state = await getStorefront();
  if (state.status === 'unknown') return { title: 'Store not available', robots: NO_INDEX };
  if (state.status === 'paused') return { title: 'Temporarily unavailable', robots: NO_INDEX };

  const brand = state.status === 'ok' ? state.brand : { name: FALLBACK_BRAND_NAME, slug: null, description: null, faviconUrl: null };
  const name = brand.name;
  const description = siteDescription(brand);
  const favicon = mediaUrl(brand.faviconUrl);

  return {
    metadataBase: new URL(await siteUrl()),
    title: { default: name, template: `%s | ${name}` },
    description,
    applicationName: name,
    openGraph: {
      type: 'website',
      siteName: name,
      locale: 'en_IN',
      title: name,
      description,
      images: [{ ...DEFAULT_OG_IMAGE, alt: name }],
    },
    twitter: { card: 'summary_large_image', title: name, description, images: [DEFAULT_OG_IMAGE.url] },
    robots: { index: true, follow: true, 'max-image-preview': 'large' },
    formatDetection: { telephone: false },
    // Client stores also use their own icon on phone home screens; the demo stays as it is.
    ...(favicon ? { icons: brand.slug === DEMO_STORE_SLUG ? { icon: favicon } : { icon: favicon, apple: favicon } } : {}),
  };
}

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  themeColor: '#ffffff',
};

/**
 * The only layout that renders the document itself. Nested layouts and the
 * root not-found page render inside <body>; a second <html> there breaks
 * hydration on every page.
 *
 * A domain no published store answers at gets a 404 with the "not available"
 * page instead of any storefront content (see app/not-found.tsx). The published template's tokens and the
 * brand's colours style everything under <body>.
 */
export default async function RootLayout({ children }: { children: ReactNode }) {
  const state = await getStorefront();
  const brand = state.status === 'ok' ? state.brand : null;
  const [site, navCategories] = await Promise.all([getStoreSite(), brand ? getNavCategories() : []]);
  // The template's tokens (and the store's own colours) for everything under <body>.
  const palette = brand ? themeStyle(brand.themeDocument.tokens, brand) : undefined;

  return (
    <html lang="en-IN">
      <head>
        {/* App Router root layout: this <head> is shared by every page (the rule targets pages/_document). */}
        {/* eslint-disable-next-line @next/next/no-page-custom-font */}
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=Montserrat:wght@400;500;600;700&family=Playfair+Display:ital,wght@0,400;0,500;1,400;1,500&family=Cormorant+Garamond:ital,wght@0,400;0,500;0,600;1,400&family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@400;500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body style={palette} data-template={brand?.theme}>
        {state.status === 'unknown' ? (
          /* Every page under it calls notFound(), so the response is a 404 and app/not-found.tsx
             shows the "store isn't available" page. */
          children
        ) : state.status === 'paused' ? (
          <StorePaused />
        ) : (
          <BrandProvider brand={brand} site={site} navCategories={navCategories}>
            {children}
          </BrandProvider>
        )}
        {/* Pro only, and only when filled in: nothing loads for other stores. */}
        {brand?.features.ads && <AdsTracking pixelId={brand.features.ads.metaPixelId} gaId={brand.features.ads.gaMeasurementId} />}
      </body>
    </html>
  );
}
