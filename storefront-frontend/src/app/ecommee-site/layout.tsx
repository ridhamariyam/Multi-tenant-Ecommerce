import type { Metadata } from 'next';
import Script from 'next/script';
import type { ReactNode } from 'react';

import { referralsOn, requireSiteHost, siteLinks } from '@/components/ecommee/site/data';
import SiteChrome from '@/components/ecommee/site/SiteChrome';
import { SITE_URL, TEAM_EMAIL, WHATSAPP_NUMBER } from '@/components/ecommee/site/site';
import { JsonLd } from '@/lib/seo';

/** Google Search Console's HTML-tag check, when GOOGLE_SITE_VERIFICATION is set. */
export function generateMetadata(): Metadata {
  const google = process.env.GOOGLE_SITE_VERIFICATION?.trim();
  return {
    // Every page sets its own title; this is for the 404 page.
    title: { absolute: 'Page not found | Ecommee' },
    applicationName: 'Ecommee',
    openGraph: { siteName: 'Ecommee', locale: 'en_IN', type: 'website' },
    twitter: { card: 'summary_large_image', title: 'Ecommee', description: 'Your own online store from ₹699 a month.' },
    icons: {
      icon: [
        { url: '/favicon.ico', sizes: '48x48' },
        { url: '/icon.svg', type: 'image/svg+xml' },
      ],
      apple: [{ url: '/apple-touch-icon.png', sizes: '180x180' }],
    },
    manifest: '/manifest.webmanifest',
    ...(google ? { verification: { google } } : {}),
  };
}

/* Google Analytics 4 for ecommee.online only: set ECOMMEE_GA_ID (G-XXXXXXX) on the storefront
   service. Nothing loads without it, and it loads after the page is interactive. */
function Analytics() {
  const id = process.env.ECOMMEE_GA_ID?.trim();
  if (!id || !/^G-[A-Z0-9]+$/.test(id)) return null;
  return (
    <>
      <Script src={`https://www.googletagmanager.com/gtag/js?id=${id}`} strategy="lazyOnload" />
      <Script id="ga4" strategy="lazyOnload">
        {`window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}gtag('js',new Date());gtag('config','${id}',{anonymize_ip:true});`}
      </Script>
    </>
  );
}

/**
 * The Ecommee website (ecommee.online). Reached only through the middleware's
 * rewrite on that domain; on a store's domain these pages are a 404.
 */
export default async function EcommeeSiteLayout({ children }: Readonly<{ children: ReactNode }>) {
  await requireSiteHost();
  const [{ consoleUrl, signupUrl }, referrals] = await Promise.all([siteLinks(), referralsOn()]);
  return (
    <SiteChrome consoleUrl={consoleUrl} signupUrl={signupUrl} extraNav={referrals ? [{ href: '/refer', label: 'Refer & earn' }] : []}>
      <JsonLd
        data={[
          {
            '@context': 'https://schema.org',
            '@type': 'Organization',
            '@id': `${SITE_URL}/#organization`,
            name: 'Ecommee',
            url: `${SITE_URL}/`,
            logo: `${SITE_URL}/ecommee/brand/icon-512.png`,
            email: TEAM_EMAIL,
            address: { '@type': 'PostalAddress', addressRegion: 'Kerala', addressCountry: 'IN' },
            areaServed: { '@type': 'Country', name: 'India' },
            contactPoint: [
              {
                '@type': 'ContactPoint',
                contactType: 'sales',
                telephone: `+${WHATSAPP_NUMBER}`,
                email: TEAM_EMAIL,
                areaServed: 'IN',
                availableLanguage: ['English', 'Malayalam'],
              },
            ],
          },
          {
            '@context': 'https://schema.org',
            '@type': 'WebSite',
            '@id': `${SITE_URL}/#website`,
            name: 'Ecommee',
            url: `${SITE_URL}/`,
            inLanguage: 'en-IN',
            publisher: { '@id': `${SITE_URL}/#organization` },
          },
        ]}
      />
      {children}
      <Analytics />
    </SiteChrome>
  );
}
