import { notFound } from 'next/navigation';

import pageStyles from '@/components/luxe/Home.module.css';
import layoutStyles from '@/app/(storefront)/StorefrontLayout.module.css';
import './client-store.css';
import ClassicFooter from '@/components/classic/ClassicFooter';
import ClassicHeader from '@/components/classic/ClassicHeader';
import EcommeeSite from '@/components/ecommee/EcommeeSite';
import PoweredBy from '@/components/PoweredBy';
import StorefrontShell from '@/components/StorefrontShell';
import SiteFooter from '@/components/theme/SiteFooter';
import SiteHeader from '@/components/theme/SiteHeader';
import { getCurrentUser } from '@/lib/auth/current-user';
import { getCart } from '@/lib/cart/read';
import { getBrand, getStoreSite, getStorefront } from '@/lib/storefront/brand';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';
import { storeDesign } from '@/lib/storefront/siteContent';
import type { RetailSkin } from '@/lib/storefront/sizeDemo';
import { PRESETS } from '@/lib/storefront/themeFallback';
import { themeStyle } from '@/lib/storefront/theme';
import { EMPTY_WISHLIST, getWishlist } from '@/lib/wishlist/read';
import type { UserProfile } from '@/types/auth';
import type { Cart, Wishlist } from '@/types/cart';

const EMPTY_CART: Cart = { id: 'guest', items: [], subtotal: '0.00', item_count: 0 };

/**
 * Resolve the session, cart and wishlist for every storefront page.
 *
 * A backend that is down degrades to a signed-out visitor with an empty
 * cart and wishlist rather than an error page: the catalogue still reads,
 * and the pages that genuinely need a session say so themselves.
 */
async function loadShellData(): Promise<{
  user: UserProfile | null;
  cart: Cart;
  wishlist: Wishlist;
}> {
  const [user, cart, wishlist] = await Promise.all([
    getCurrentUser().catch(() => null),
    getCart().catch(() => EMPTY_CART),
    getWishlist().catch(() => EMPTY_WISHLIST),
  ]);

  return { user, cart, wishlist };
}

/** Nested inside app/layout.tsx, which owns <html>, <head> and <body>. */
export default async function StorefrontLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  // No store at this address: a real 404 (the root layout shows the "store isn't available" page).
  if ((await getStorefront()).status === 'unknown') notFound();
  const [{ user, cart, wishlist }, brand] = await Promise.all([loadShellData(), getBrand()]);
  // The platform's root domain (ecommee.online) is the Ecommee website, not a shop.
  if (brand?.platformHome) {
    return (
      <StorefrontShell user={user} cart={cart} wishlist={wishlist}>
        <EcommeeSite home={brand.platformHome} site={await getStoreSite()}>
          {children}
        </EcommeeSite>
      </StorefrontShell>
    );
  }
  // Set again here: the shared page styles (pageStyles.page) define the same names on this element.
  // Classic (every plan; Basic's only template) has its own size.co.uk header and footer.
  // SIZE_DEMO=1 (local dev only): Classic with size.co.uk's own content, for reference.
  // The size-style home is Classic's look; any other template draws its own.
  const demo = brand?.platformHome || (brand && brand.themeDocument.template !== 'classic') ? null : await storeDesign(brand);
  // The demo wears Classic's own palette, not the store's colours.
  const skin = demo?.skin;
  const style = demo
    ? {
        ...themeStyle(skin ? skinTokens(skin) : PRESETS.classic.tokens, null),
        // The size.co.uk reference wears its own palette; Slyd and client stores keep Classic's accent.
        ...(demo.accent && {
          '--t-classic-accent': demo.accent.bg,
          '--t-classic-accent-ink': demo.accent.ink,
          '--t-classic-band-ink': demo.accent.band,
          '--t-classic-dark': demo.accent.dark,
          // Header and footer in the demo's dark colour, not the preset's brand colour.
          '--t-brand-dark': demo.accent.dark,
          ...(demo.accent.whiteLogo && { '--t-logo-filter': 'brightness(0) invert(1)' }),
        }),
        ...(skin && skinStyle(skin)),
      }
    : brand
      ? themeStyle(brand.themeDocument.tokens, brand)
      : undefined;
  // Client stores (every Classic store but the demo) also dress their info pages in their skin;
  // the demo's pages stay exactly as they are.
  const storePages = skin && brand?.slug !== DEMO_STORE_SLUG ? 'retail' : undefined;
  const classic = demo !== null || (brand?.themeDocument.template ?? 'classic') === 'classic';

  return (
    <StorefrontShell user={user} cart={cart} wishlist={wishlist}>
      <div className={`page-wraper ${pageStyles.page} ${layoutStyles.shell}`} style={style} data-skin={skin ? 'retail' : undefined} data-store-pages={storePages}>
        {classic ? <ClassicHeader demo={demo?.header} /> : <SiteHeader />}
        <div className={layoutStyles.content}>{children}</div>
        {classic ? <ClassicFooter demo={demo?.footer} /> : <SiteFooter />}
        {/* Basic only (switched off for the live client and the demo); a footer with its own credit line skips it. */}
        {brand?.features.poweredByFooter && !demo?.footer?.credit && <PoweredBy />}
      </div>
    </StorefrontShell>
  );
}

/** The store's pages (shop, product, bag, checkout) in the skin's palette: white, its colour for buttons, grey cards, 4px corners. */
function skinTokens(skin: RetailSkin) {
  const { tokens } = PRESETS.classic;
  return {
    ...tokens,
    colors: { background: '#ffffff', surface: skin.card, text: skin.text, muted: skin.muted, accent: skin.primary },
    radius: 'small' as const,
  };
}

/** The retail look's own names (Classic header, home and footer read them under [data-skin='retail']). */
function skinStyle(skin: RetailSkin) {
  return {
    '--s-primary': skin.primary,
    '--s-dark': skin.dark,
    '--s-accent': skin.accent,
    '--s-hover': skin.hover,
    '--s-card': skin.card,
    '--s-text': skin.text,
    '--s-muted': skin.muted,
    '--s-line': skin.line,
    '--t-text': skin.text,
    '--t-brand-dark': skin.dark,
  };
}
