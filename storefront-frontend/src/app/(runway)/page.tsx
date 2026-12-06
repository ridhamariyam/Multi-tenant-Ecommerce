import type { Metadata } from 'next';
import { redirect } from 'next/navigation';

import { AuthProvider } from '@/context/AuthContext';
import { SignInModalProvider } from '@/context/SignInModalContext';
import { apiRequest } from '@/lib/api/client';
import { getCurrentUser } from '@/lib/auth/current-user';
import { getCart } from '@/lib/cart/read';
import { absoluteUrl, DEFAULT_OG_IMAGE, JsonLd } from '@/lib/seo';
import StreetHome from '@/components/street/StreetHome';
import { loadStreetHome } from '@/components/street/loadStreetHome';
import { brandName, getBrand } from '@/lib/storefront/brand';
import { isStreetTheme } from '@/lib/storefront/theme';
import { EMPTY_WISHLIST, getWishlist } from '@/lib/wishlist/read';
import type { Cart } from '@/types/cart';
import type { ProductSummaryStorefront } from '@/types/catalogue';

import ProductGridHome from './_home/ProductGridHome';
import RunwayClient from './_runway/RunwayClient';
import { loadRunwayLooks } from './_runway/load';
import { renderRunwayMarkup } from './_runway/markup';

/** GET /storefront/home: which home this store shows (the API decides, per brand). */
interface StorefrontHome {
  layout: 'looks' | 'demo_looks' | 'products';
  look_count: number;
  subtitle: string | null;
  products: ProductSummaryStorefront[];
}

const EMPTY_CART: Cart = { id: 'guest', items: [], subtotal: '0.00', item_count: 0 };

const loadHome = () => apiRequest<StorefrontHome>('/storefront/home', { cache: 'no-store' }).catch(() => null);

export async function generateMetadata(): Promise<Metadata> {
  const [name, home, brand] = await Promise.all([brandName(), loadHome(), getBrand()]);
  const runway = !isStreetTheme(brand?.theme) && (home?.layout === 'looks' || home?.layout === 'demo_looks');
  const title = runway ? `${name} — Try the Look` : name;
  const description = runway
    ? 'Complete looks, styled head to toe. Explore the runway, tap a pin to see each piece, and add the whole look to your bag.'
    : (brand?.description ?? `Shop ${name} online.`);
  return {
    title: { absolute: title },
    description,
    alternates: { canonical: '/' },
    openGraph: { title, description, url: '/', images: [DEFAULT_OG_IMAGE] },
  };
}

/** The cart badge and account link are per visitor, so this page is never statically cached. */
export const dynamic = 'force-dynamic';

export default async function RunwayHome() {
  const home = await loadHome();
  // API unreachable: the catalogue page has its own error handling.
  if (!home) redirect('/products');

  // The street theme (Basic plan default) always shows its product-led home.
  const brand = await getBrand();
  if (isStreetTheme(brand?.theme)) {
    const [data, cart, user, wishlist] = await Promise.all([
      loadStreetHome(),
      getCart().catch(() => null),
      getCurrentUser().catch(() => null),
      getWishlist().catch(() => EMPTY_WISHLIST),
    ]);
    return (
      <StreetHome
        storeName={brand?.name ?? (await brandName())}
        description={brand?.description ?? null}
        featured={home.products}
        data={data}
        user={user}
        cart={cart ?? EMPTY_CART}
        wishlist={wishlist}
      />
    );
  }

  const [looks, cart, user] = await Promise.all([
    home.layout === 'products' ? Promise.resolve([]) : loadRunwayLooks(home.layout === 'demo_looks'),
    getCart().catch(() => null),
    getCurrentUser().catch(() => null),
  ]);

  // No lookbook to show (or every look's products went missing): a product grid home.
  if (looks.length === 0) {
    const wishlist = await getWishlist().catch(() => EMPTY_WISHLIST);
    return (
      <ProductGridHome
        storeName={brand?.name ?? (await brandName())}
        description={brand?.description ?? null}
        products={home.products}
        user={user}
        cart={cart ?? EMPTY_CART}
        wishlist={wishlist}
      />
    );
  }

  const first = looks[0]?.model.src;
  const [homeUrl, storeName] = await Promise.all([absoluteUrl('/'), brandName()]);

  return (
    <div className="cliq">
      <JsonLd
        data={[
          { '@context': 'https://schema.org', '@type': 'Organization', name: storeName, url: homeUrl, logo: `${homeUrl}icon.svg` },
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
      {first ? <link rel="preload" as="image" href={first} fetchPriority="high" /> : null}
      {/* Sign-in redirects land on /?signin=1, so the modal has to live on this page too. */}
      <AuthProvider user={user}>
        <SignInModalProvider>
          <RunwayClient initialCount={cart?.item_count ?? 0} />
        </SignInModalProvider>
      </AuthProvider>
      <main dangerouslySetInnerHTML={{ __html: renderRunwayMarkup(looks) }} />
    </div>
  );
}
