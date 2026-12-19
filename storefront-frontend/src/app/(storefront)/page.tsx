import type { Metadata } from 'next';

import ClassicHome from '@/components/classic/ClassicHome';
import EcommeeHome from '@/components/ecommee/EcommeeHome';
import SizeDemoHome from '@/components/classic/SizeDemoHome';
import ThemeHome from '@/components/theme/ThemeHome';
import { catalogueApi } from '@/lib/api/catalogue';
import { listPlans } from '@/lib/api/plans';
import { formatMoney } from '@/lib/format';
import { mediaUrl } from '@/lib/media';
import { absoluteUrl, DEFAULT_OG_IMAGE, JsonLd } from '@/lib/seo';
import { brandName, getBrand, getStoreSite } from '@/lib/storefront/brand';
import { loadCategories, loadHome } from '@/lib/storefront/home';
import { classicDesign } from '@/lib/storefront/design';
import type { DemoBlock, DemoProduct } from '@/lib/storefront/sizeDemo';
import { fallbackTheme } from '@/lib/storefront/themeFallback';

export async function generateMetadata(): Promise<Metadata> {
  const [name, brand, site] = await Promise.all([brandName(), getBrand(), getStoreSite()]);
  // The size-style home is Classic's look; any other template draws its own.
  const demo = brand?.platformHome || (brand && brand.themeDocument.template !== 'classic') ? null : await classicDesign(brand);
  if (demo) {
    const description = `Shop at ${demo.name}.`;
    return {
      title: { absolute: demo.name },
      description,
      alternates: { canonical: '/' },
      openGraph: { title: demo.name, description, url: '/', images: [DEFAULT_OG_IMAGE] },
    };
  }
  if (brand?.platformHome) {
    const title = 'Ecommee: your own online store';
    const about = 'Ecommee gives brands in India their own online store with payments, cash on delivery, invoices and shipping, run from one console.';
    return {
      title: { absolute: title },
      description: about,
      alternates: { canonical: '/' },
      openGraph: { title, description: about, url: '/', images: [DEFAULT_OG_IMAGE] },
    };
  }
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
  // The size-style home is Classic's look; any other template draws its own.
  const demo = brand?.platformHome || (brand && brand.themeDocument.template !== 'classic') ? null : await classicDesign(brand);
  if (brand?.platformHome) {
    const homeUrl = await absoluteUrl('/');
    return (
      <>
        <JsonLd data={{ '@context': 'https://schema.org', '@type': 'Organization', name: 'Ecommee', url: homeUrl }} />
        <EcommeeHome home={brand.platformHome} plans={await listPlans()} />
      </>
    );
  }
  const theme = brand?.themeDocument ?? fallbackTheme(null);
  const storeName = demo ? demo.name : (brand?.name ?? (await brandName()));
  const data = await loadHome(theme.sections.filter(section => section.enabled));
  const homeUrl = await absoluteUrl('/');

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
        <SizeDemoHome blocks={await withStoreCategories(await withStoreProducts(demo.home, storeName, brand?.currency ?? 'INR'))} storeName={demo.name} />
      ) : theme.template === 'classic' ? (
        <ClassicHome theme={theme} storeName={storeName} description={brand?.description ?? null} site={site} data={data} />
      ) : (
        <ThemeHome theme={theme} storeName={storeName} description={brand?.description ?? null} site={site} data={data} />
      )}
    </main>
  );
}

/**
 * Fill the template's `fromStore` product rows with the store's newest products, in turn: the
 * first row takes the newest, the next row the ones after. A row the store can't fill keeps the
 * template's own products, or is dropped if it has none.
 */
async function withStoreProducts(blocks: DemoBlock[], storeName: string, currency: string): Promise<DemoBlock[]> {
  const wanted = blocks.reduce((n, b) => n + ((b.kind === 'products' && b.fromStore) || 0), 0);
  if (!wanted) return blocks;
  // A row the store can't fill keeps the template's own products, if it lists any.
  const keep = (b: DemoBlock) => (b.kind === 'products' && b.products.length ? [b] : []);
  let products: DemoProduct[] = [];
  try {
    const page = await catalogueApi.listProducts({ page_size: Math.min(wanted, 100), sort: 'newest' });
    products = page.items.map(p => {
      const image = mediaUrl(p.primary_image?.url) ?? '';
      return {
        id: p.id,
        href: `/products/${encodeURIComponent(p.slug ?? p.id)}`,
        brand: p.brand ?? storeName,
        name: p.name,
        price: p.price_from ? formatMoney(p.price_from, currency) : '',
        image,
        hover: image,
        badge: p.in_stock ? null : 'Sold out',
      };
    }).filter(p => p.image);
  } catch {
    // The home still renders without the rows; the shop page lists everything.
  }
  let next = 0;
  return blocks.flatMap(b => {
    if (b.kind !== 'products' || !b.fromStore) return [b];
    const row = products.slice(next, next + b.fromStore);
    next += row.length;
    return row.length ? [{ ...b, products: row }] : keep(b);
  });
}

/**
 * Fill the template's `fromStore` category cards with the store's own categories that have a pictured product.
 * A store with none keeps the template's own cards; a row left with no cards is dropped.
 */
async function withStoreCategories(blocks: DemoBlock[]): Promise<DemoBlock[]> {
  const wanted = blocks.reduce((n, b) => Math.max(n, (b.kind === 'cards' && b.fromStore) || 0), 0);
  if (!wanted) return blocks;
  const categories = (await loadCategories(wanted).catch(() => [])).filter(c => c.image);
  return blocks.flatMap(b => {
    if (b.kind !== 'cards' || !b.fromStore) return [b];
    const cards = categories.slice(0, b.fromStore).map(c => ({ image: c.image as string, href: c.href, alt: c.name, label: c.name }));
    if (cards.length) return [{ ...b, cards }];
    return b.cards.length ? [b] : [];
  });
}
