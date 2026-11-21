'use client';



import { usePathname } from 'next/navigation';
import { useEffect } from 'react';
import { ToastContainer } from 'react-toastify';
import 'react-toastify/dist/ReactToastify.css';
import './StorefrontToast.css';

import ScrollToTopButton from '@/constant/ScrollToTopButton';
import { AuthProvider } from '@/context/AuthContext';
import { CartProvider } from '@/context/CartContext';
import { SignInModalProvider } from '@/context/SignInModalContext';
import { WishlistProvider } from '@/context/WishlistContext';
import CartDrawer from '@/components/luxe/CartDrawer';
import type { UserProfile } from '@/types/auth';
import type { Cart, Wishlist } from '@/types/cart';

/**
 * The template's browser-side chrome, split out of the layout.
 *
 * The layout itself has to be a server component so it can read the session
 * cookie and the cart before rendering; the vendor CSS, the WOW animations
 * and the providers all need the browser, so they live here and receive
 * what the server resolved as props.
 */
export default function StorefrontShell({
  user,
  cart,
  wishlist,
  children,
}: {
  user: UserProfile | null;
  cart: Cart;
  wishlist: Wishlist;
  children: React.ReactNode;
}) {
  const path = usePathname();

  useEffect(() => {
    // Placeholder "#" links in theme markup must not jump to the top of the page.
    const handleClick = (event: Event) => event.preventDefault();
    let links: NodeListOf<Element> | null = null;
    const timer = window.setTimeout(() => {
      links = document.querySelectorAll('a[href="#"]');
      links.forEach(link => link.addEventListener('click', handleClick));
    }, 600);
    return () => {
      window.clearTimeout(timer);
      links?.forEach(link => link.removeEventListener('click', handleClick));
    };
  }, [path]);

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      const { WOW } = await import('wowjs');
      if (cancelled) return;
      const wow = new WOW({
        boxClass: 'wow',
        animateClass: 'animated',
        offset: 0,
        mobile: false,
        once: true,
        live: false,
        callback: function (box: HTMLElement) {
          box.classList.add('will-animate');
          box.classList.add('animated');
        },
      });
      wow.init();
    }, 100);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [path]);

  return (
    <>
      <AuthProvider user={user}>
        <SignInModalProvider>
          <CartProvider initialCart={cart}>
            <WishlistProvider initialWishlist={wishlist}>
              {children}
              <CartDrawer />
            </WishlistProvider>
          </CartProvider>
        </SignInModalProvider>
      </AuthProvider>
      {path !== '/' && path !== '/home' && <ScrollToTopButton />}
      <ToastContainer
        position="top-right"
        autoClose={3200}
        closeOnClick={false}
        hideProgressBar
        pauseOnFocusLoss
        pauseOnHover
        role="status"
      />
    </>
  );
}
