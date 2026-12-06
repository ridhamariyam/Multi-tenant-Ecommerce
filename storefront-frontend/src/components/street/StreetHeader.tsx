'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { type FormEvent, useEffect, useState } from 'react';

import {
  BagIcon,
  ChevronLeftIcon,
  ChevronRightIcon,
  CloseIcon,
  MenuIcon,
  SearchIcon,
} from '@/app/(storefront)/(home)/home/_components/luxe/Icons';
import BrandLogo from '@/components/BrandLogo';
import LuxeAccountNav from '@/components/luxe/LuxeAccountNav';
import LuxeWishlistButton from '@/components/luxe/LuxeWishlistButton';
import { useBrand } from '@/context/BrandContext';
import { useCart } from '@/context/CartContext';

import styles from './Street.module.css';

/** How long each promo message shows before the next, in ms. */
const PROMO_INTERVAL = 5000;

/** Messages about what every store on the platform really offers. */
const PROMOS = [
  { text: 'Secure checkout with UPI, cards and net banking', href: '/products' },
  { text: 'Track your order any time, no account needed', href: '/track-order' },
  { text: 'New in: shop the latest drops', href: '/products?sort=newest' },
];

function PromoBar() {
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);

  useEffect(() => {
    if (paused) return;
    const timer = window.setInterval(() => setIndex(i => (i + 1) % PROMOS.length), PROMO_INTERVAL);
    return () => window.clearInterval(timer);
  }, [paused]);

  const promo = PROMOS[index];
  const step = (by: number) => setIndex(i => (i + by + PROMOS.length) % PROMOS.length);

  return (
    <div
      className={styles.promo}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onBlur={() => setPaused(false)}>
      <div className={`${styles.container} ${styles.promoInner}`}>
        <button type="button" className={styles.promoArrow} onClick={() => step(-1)} aria-label="Previous message">
          <ChevronLeftIcon size={14} />
        </button>
        <p className={styles.promoText} key={index} aria-live="polite">
          <Link href={promo.href}>{promo.text}</Link>
        </p>
        <button type="button" className={styles.promoArrow} onClick={() => step(1)} aria-label="Next message">
          <ChevronRightIcon size={14} />
        </button>
      </div>
    </div>
  );
}

function CartLink() {
  const { itemCount } = useCart();
  return (
    <Link href="/cart" data-cart-trigger aria-label={itemCount > 0 ? `Cart, ${itemCount} items` : 'My cart'}>
      <BagIcon size={20} />
      {itemCount > 0 && (
        <span className={styles.countBadge} aria-hidden="true">
          {itemCount > 99 ? '99+' : itemCount}
        </span>
      )}
    </Link>
  );
}

function SearchBox() {
  const router = useRouter();
  const [query, setQuery] = useState('');

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmed = query.trim();
    router.push(trimmed ? `/search-result?q=${encodeURIComponent(trimmed)}` : '/search-result');
  }

  return (
    <form className={styles.search} role="search" onSubmit={submit}>
      <SearchIcon size={16} />
      <label htmlFor="street-search" className={styles.visuallyHidden}>
        Search products
      </label>
      <input
        id="street-search"
        type="search"
        name="q"
        value={query}
        onChange={event => setQuery(event.target.value)}
        placeholder="Search products and brands..."
        autoComplete="off"
        enterKeyHint="search"
      />
    </form>
  );
}

/**
 * Street theme header: orange rotating promo bar, near-black bar with the
 * logo, a pill search and account/wishlist/bag, then the category nav.
 * On narrow screens the nav moves into a slide-out drawer.
 */
export default function StreetHeader() {
  const brand = useBrand();
  const pathname = usePathname();
  const [drawerOpen, setDrawerOpen] = useState(false);

  const links = [
    { label: 'New In', href: '/products?sort=newest' },
    ...brand.navCategories.map(category => ({ label: category.name, href: category.href })),
    { label: 'Shop All', href: '/products' },
  ];

  // Close the drawer whenever the route changes.
  useEffect(() => setDrawerOpen(false), [pathname]);

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && setDrawerOpen(false);
    document.addEventListener('keydown', onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = overflow;
    };
  }, [drawerOpen]);

  return (
    <div className={styles.root}>
      <PromoBar />
      <header className={styles.header} data-storefront-header>
        <div className={`${styles.container} ${styles.headerMain}`}>
          <button
            type="button"
            className={styles.menuButton}
            aria-label="Open menu"
            aria-expanded={drawerOpen}
            onClick={() => setDrawerOpen(true)}>
            <MenuIcon size={22} />
          </button>

          <Link href="/" className={styles.logo} aria-label={`${brand.name} home`}>
            <BrandLogo
              cliqMark={<span className={styles.logoText}>{brand.name}</span>}
              className={styles.logoImage}
              textClassName={styles.logoText}
            />
          </Link>

          <SearchBox />

          <div className={styles.icons}>
            <LuxeAccountNav />
            <LuxeWishlistButton />
            <CartLink />
          </div>
        </div>

        <nav className={styles.nav} aria-label="Primary">
          <ul className={`${styles.container} ${styles.navList}`}>
            {links.map(link => (
              <li key={link.href}>
                <Link href={link.href} className={styles.navLink}>
                  {link.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </header>

      <div className={`${styles.drawer} ${drawerOpen ? styles.drawerOpen : ''}`} aria-hidden={!drawerOpen}>
        <div className={styles.drawerOverlay} onClick={() => setDrawerOpen(false)} />
        <div className={styles.drawerPanel} role="dialog" aria-modal="true" aria-label="Menu">
          <div className={styles.drawerHead}>
            <span>Menu</span>
            <button type="button" onClick={() => setDrawerOpen(false)} aria-label="Close menu">
              <CloseIcon size={22} />
            </button>
          </div>
          <ul className={styles.drawerLinks}>
            {[...links, { label: 'Track Order', href: '/track-order' }, { label: 'Contact', href: '/contact' }].map(
              link => (
                <li key={link.href}>
                  <Link href={link.href} tabIndex={drawerOpen ? 0 : -1}>
                    {link.label}
                    <ChevronRightIcon size={14} />
                  </Link>
                </li>
              ),
            )}
          </ul>
        </div>
      </div>
    </div>
  );
}
