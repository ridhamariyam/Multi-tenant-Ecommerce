'use client';

import { useEffect, useMemo, useState } from 'react';

import ClassicFooter from '@/components/classic/ClassicFooter';
import ClassicHeader from '@/components/classic/ClassicHeader';
import ClassicHome from '@/components/classic/ClassicHome';
import { AuthProvider } from '@/context/AuthContext';
import { BrandProvider } from '@/context/BrandContext';
import { CartProvider } from '@/context/CartContext';
import { SignInModalProvider } from '@/context/SignInModalContext';
import { WishlistProvider } from '@/context/WishlistContext';
import { themeStyle } from '@/lib/storefront/theme';

import {
  BASIC_THEME,
  type PreviewMessage,
  type PreviewStore,
  previewBrand,
  previewCategories,
  previewHome,
  previewSite,
} from './model';

const EMPTY_CART = { id: 'preview', items: [], subtotal: '0.00', item_count: 0 };
const EMPTY_WISHLIST = { id: 'preview', items: [], item_count: 0 };

/**
 * A visitor's store as a Basic store draws it: the real Classic header, home
 * and footer, fed from the Try Basic form through postMessage. Nothing in
 * here talks to a store: links, forms and wishlist buttons are inert.
 */
export default function PreviewFrame() {
  const [store, setStore] = useState<PreviewStore | null>(null);

  useEffect(() => {
    const receive = (event: MessageEvent<PreviewMessage>) => {
      if (event.origin !== window.location.origin || event.data?.type !== 'ecommee-preview') return;
      setStore(event.data.store);
    };
    window.addEventListener('message', receive);
    window.parent?.postMessage({ type: 'ecommee-preview-ready' } satisfies PreviewMessage, window.location.origin);

    // A preview, not a shop: nothing navigates, submits or saves.
    const inert = (event: Event) => {
      const target = event.target as Element | null;
      if (!target) return;
      const button = target.closest('button');
      const keep = button && /previous|next|slide|menu|close/i.test(button.getAttribute('aria-label') ?? '');
      if (target.closest('a') || (button && !keep)) {
        event.preventDefault();
        event.stopPropagation();
      }
    };
    const noSubmit = (event: Event) => event.preventDefault();
    document.addEventListener('click', inert, true);
    document.addEventListener('submit', noSubmit, true);
    return () => {
      window.removeEventListener('message', receive);
      document.removeEventListener('click', inert, true);
      document.removeEventListener('submit', noSubmit, true);
    };
  }, []);

  const view = useMemo(() => {
    if (!store) return null;
    const origin = window.location.origin;
    const brand = previewBrand(store, origin);
    const site = previewSite(store);
    const nav = previewCategories(store).map(name => ({
      name,
      href: `/collections/${name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}`,
    }));
    return { brand, site, nav, data: previewHome(store, origin) };
  }, [store]);

  if (!view) return <p style={{ padding: 24, fontFamily: 'sans-serif' }}>Loading your preview…</p>;

  return (
    <AuthProvider user={null}>
      <SignInModalProvider>
        <CartProvider initialCart={EMPTY_CART}>
          <WishlistProvider initialWishlist={EMPTY_WISHLIST}>
            <BrandProvider brand={view.brand} site={view.site} navCategories={view.nav.slice(0, 6)}>
              <div style={themeStyle(BASIC_THEME.tokens, view.brand)}>
                <ClassicHeader />
                <ClassicHome
                  theme={BASIC_THEME}
                  storeName={view.brand.name}
                  description={view.brand.description}
                  site={view.site}
                  data={view.data}
                />
                <ClassicFooter />
              </div>
            </BrandProvider>
          </WishlistProvider>
        </CartProvider>
      </SignInModalProvider>
    </AuthProvider>
  );
}
