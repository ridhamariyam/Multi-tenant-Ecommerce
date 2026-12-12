import pageStyles from '@/app/(storefront)/(home)/home/_components/luxe/Home.module.css';
import layoutStyles from '@/app/(storefront)/StorefrontLayout.module.css';
import ClassicFooter from '@/components/classic/ClassicFooter';
import ClassicHeader from '@/components/classic/ClassicHeader';
import EcommeeSite from '@/components/ecommee/EcommeeSite';
import StorefrontShell from '@/components/StorefrontShell';
import SiteFooter from '@/components/theme/SiteFooter';
import SiteHeader from '@/components/theme/SiteHeader';
import { getCurrentUser } from '@/lib/auth/current-user';
import { getCart } from '@/lib/cart/read';
import { getBrand, getStoreSite } from '@/lib/storefront/brand';
import { sizeDemo, VIOLET_LOOK } from '@/lib/storefront/sizeDemo';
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
  const demo = brand?.platformHome || (brand && brand.themeDocument.template !== 'classic') ? null : sizeDemo(brand?.slug);
  // The demo wears Classic's own palette, not the store's colours.
  const style = demo
    ? {
        ...themeStyle(PRESETS.classic.tokens, null),
        // The size.co.uk reference wears its own palette; Slyd keeps Classic's accent.
        ...(demo.accent && {
          '--t-classic-accent': demo.accent.bg,
          '--t-classic-accent-ink': demo.accent.ink,
          '--t-classic-band-ink': demo.accent.band,
          '--t-classic-dark': demo.accent.dark,
          // Header and footer in the demo's dark colour, not the preset's brand colour.
          '--t-brand-dark': demo.accent.dark,
          ...(demo.accent.whiteLogo && { '--t-logo-filter': 'brightness(0) invert(1)' }),
        }),
        // The violet look: its palette for every page (listing, product, cart, checkout, account).
        ...(demo.look === 'violet' && {
          '--t-bg': VIOLET_LOOK.background,
          '--t-surface': VIOLET_LOOK.card,
          '--t-text': VIOLET_LOOK.ink,
          '--t-muted': VIOLET_LOOK.muted,
          '--t-accent': VIOLET_LOOK.primary,
          '--t-on-accent': '#ffffff',
          '--t-accent-ink': VIOLET_LOOK.primary,
          '--t-line': VIOLET_LOOK.line,
          '--t-radius': '6px',
          '--t-radius-card': '6px',
          '--t-brand-dark': VIOLET_LOOK.dark,
          '--t-classic-accent': VIOLET_LOOK.primary,
          '--t-classic-accent-ink': '#ffffff',
          '--t-classic-band-ink': VIOLET_LOOK.dark,
          '--t-classic-dark': VIOLET_LOOK.dark,
          '--v-primary': VIOLET_LOOK.primary,
          '--v-dark': VIOLET_LOOK.dark,
          '--v-accent': VIOLET_LOOK.accent,
          '--v-card': VIOLET_LOOK.card,
          '--v-ink': VIOLET_LOOK.ink,
          '--v-muted': VIOLET_LOOK.muted,
          '--v-line': VIOLET_LOOK.line,
          '--v-hover': VIOLET_LOOK.hover,
        }),
      }
    : brand
      ? themeStyle(brand.themeDocument.tokens, brand)
      : undefined;
  const classic = demo !== null || (brand?.themeDocument.template ?? 'classic') === 'classic';

  return (
    <StorefrontShell user={user} cart={cart} wishlist={wishlist}>
      <div className={`page-wraper ${pageStyles.page} ${layoutStyles.shell}`} style={style} data-classic-look={demo?.look}>
        {classic ? <ClassicHeader demo={demo?.header} /> : <SiteHeader />}
        <div className={layoutStyles.content}>{children}</div>
        {classic ? <ClassicFooter demo={demo?.footer} /> : <SiteFooter />}
      </div>
    </StorefrontShell>
  );
}
