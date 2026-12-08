import type { Metadata } from 'next';

import ClassicHome from '@/components/classic/ClassicHome';
import SizeDemoHome from '@/components/classic/SizeDemoHome';
import ThemeHome from '@/components/theme/ThemeHome';
import { absoluteUrl, DEFAULT_OG_IMAGE, JsonLd } from '@/lib/seo';
import { brandName, getBrand, getStoreSite } from '@/lib/storefront/brand';
import { loadHome } from '@/lib/storefront/home';
import { sizeDemo } from '@/lib/storefront/sizeDemo';
import { fallbackTheme } from '@/lib/storefront/themeFallback';

export async function generateMetadata(): Promise<Metadata> {
  const [name, brand, site] = await Promise.all([brandName(), getBrand(), getStoreSite()]);
  const description = site.tagline || brand?.description || `Shop ${name} online.`;
  return {
    title: { absolute: name },
    description,
    alternates: { canonical: '/' },
    openGraph: { title: name, description, url: '/', images: [DEFAULT_OG_IMAGE] },
  };
}

/** The cart badge and account link are per visitor, so this page is never statically cached. */
export const dynamic = 'force-dynamic';

/** The store's home: whatever its published theme lists, in order; Classic draws it the size.co.uk way. */
export default async function Home() {
  const [brand, site] = await Promise.all([getBrand(), getStoreSite()]);
  const theme = brand?.themeDocument ?? fallbackTheme(null);
  const storeName = brand?.name ?? (await brandName());
  const data = await loadHome(theme.sections.filter(section => section.enabled));
  const homeUrl = await absoluteUrl('/');
  const demo = sizeDemo();

  return (
    <main>
      <JsonLd
        data={[
          { '@context': 'https://schema.org', '@type': 'Organization', name: storeName, url: homeUrl },
          {
            '@context': 'https://schema.org',
            '@type': 'WebSite',
            name: storeName,
            url: homeUrl,
            potentialAction: {
              '@type': 'SearchAction',
              target: { '@type': 'EntryPoint', urlTemplate: `${homeUrl}search-result?q={search_term_string}` },
              'query-input': 'required name=search_term_string',
            },
          },
        ]}
      />
      {demo ? (
        <SizeDemoHome blocks={demo.home} storeName={storeName} />
      ) : theme.template === 'classic' ? (
        <ClassicHome theme={theme} storeName={storeName} description={brand?.description ?? null} site={site} data={data} />
      ) : (
        <ThemeHome theme={theme} storeName={storeName} description={brand?.description ?? null} site={site} data={data} />
      )}
    </main>
  );
}
