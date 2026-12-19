import StorefrontShell from '@/components/StorefrontShell';
import StoreUnavailable from '@/components/StoreUnavailable';
import SiteFooter from '@/components/theme/SiteFooter';
import SiteHeader from '@/components/theme/SiteHeader';
import layoutStyles from '@/app/(storefront)/StorefrontLayout.module.css';
import NotFoundPage from '@/app/(storefront)/_components/not-found/NotFoundPage';
import { getCurrentUser } from '@/lib/auth/current-user';
import { getCart } from '@/lib/cart/read';
import { getStorefront } from '@/lib/storefront/brand';
import { EMPTY_WISHLIST, getWishlist } from '@/lib/wishlist/read';
import type { Cart } from '@/types/cart';

export const metadata = {
  title: 'Page not found',
  description: "The page you're looking for doesn't exist or may have been moved.",
};

const EMPTY_CART: Cart = { id: 'guest', items: [], subtotal: '0.00', item_count: 0 };

export default async function RootNotFound() {
  // No store at this address (unknown, unpublished or suspended): Ecommee's own page, no store chrome.
  if ((await getStorefront()).status === 'unknown') return <StoreUnavailable />;
  const [user, cart, wishlist] = await Promise.all([
    getCurrentUser().catch(() => null),
    getCart().catch(() => EMPTY_CART),
    getWishlist().catch(() => EMPTY_WISHLIST),
  ]);

  // Rendered inside app/layout.tsx, which owns <html>, <head> and the fonts.
  return (
    <StorefrontShell user={user} cart={cart} wishlist={wishlist}>
      <div className={`page-wraper ${layoutStyles.shell}`}>
        <SiteHeader />
        <main className={layoutStyles.content}><NotFoundPage /></main>
        <SiteFooter />
      </div>
    </StorefrontShell>
  );
}
