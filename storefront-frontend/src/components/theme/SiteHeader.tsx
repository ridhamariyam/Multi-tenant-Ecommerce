'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { type FormEvent, useEffect, useState } from 'react';

import { useAuth } from '@/context/AuthContext';
import { useBrand } from '@/context/BrandContext';
import { useCart } from '@/context/CartContext';
import { useSignInModal } from '@/context/SignInModalContext';
import { mediaUrl } from '@/lib/media';

import { BagGlyph, CloseGlyph, HeartGlyph, MenuGlyph, PersonGlyph, SearchGlyph } from './icons';
import styles from './Theme.module.css';

/**
 * The header for Classic and Pulse: announcement bar, logo, category links,
 * search, account, wishlist and bag. On phones the links move into a drawer
 * and the logo sits in the middle; the template decides the look through
 * CSS (data-template on <body>), not through different markup.
 */
export default function SiteHeader() {
  const brand = useBrand();
  const { itemCount, openCartDrawer } = useCart();
  const { user } = useAuth();
  const { openSignIn } = useSignInModal();
  const router = useRouter();
  const path = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [logoFailed, setLogoFailed] = useState(false);

  // Close the drawer and the search row when the page changes.
  useEffect(() => {
    setMenuOpen(false);
    setSearchOpen(false);
  }, [path]);

  useEffect(() => {
    if (!menuOpen) return;
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && setMenuOpen(false);
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
    };
  }, [menuOpen]);

  const search = (event: FormEvent) => {
    event.preventDefault();
    const q = query.trim();
    if (q) router.push(`/search-result?q=${encodeURIComponent(q)}`);
  };

  const links = [
    ...brand.navCategories.slice(0, 6).map(c => ({ label: c.name, href: c.href })),
    { label: 'Shop all', href: '/products' },
  ];
  const announcement = brand.site?.announcement ?? null;
  const logo = mediaUrl(brand.logoUrl);

  return (
    <>
      {announcement && (
        <div className={styles.announcement} role="region" aria-label="Announcement">
          {announcement.link ? <Link href={announcement.link}>{announcement.text}</Link> : <span>{announcement.text}</span>}
        </div>
      )}
      <header className={styles.header} data-storefront-header>
        <div className={styles.headerInner}>
          <button
            type="button"
            className={`${styles.iconButton} ${styles.menuButton}`}
            aria-label="Open menu"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen(true)}>
            <MenuGlyph />
          </button>

          <Link href="/" className={styles.logo} aria-label={`${brand.name} home`}>
            {logo && !logoFailed ? (
              // eslint-disable-next-line @next/next/no-img-element -- per-brand upload, any size
              <img src={logo} alt={brand.name} className={styles.logoImage} onError={() => setLogoFailed(true)} />
            ) : (
              <span className={styles.logoText}>{brand.name}</span>
            )}
          </Link>

          <nav className={styles.nav} aria-label="Main">
            <ul>
              {links.map(link => (
                <li key={link.href + link.label}>
                  <Link href={link.href} aria-current={path === link.href ? 'page' : undefined}>
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </nav>

          <div className={styles.actions}>
            <button
              type="button"
              className={styles.iconButton}
              aria-label="Search"
              aria-expanded={searchOpen}
              onClick={() => setSearchOpen(open => !open)}>
              <SearchGlyph />
            </button>
            {brand.customerAccounts &&
              (user ? (
                <Link href="/account" className={`${styles.iconButton} ${styles.hideOnPhone}`} aria-label="My account">
                  <PersonGlyph />
                </Link>
              ) : (
                <button type="button" className={`${styles.iconButton} ${styles.hideOnPhone}`} aria-label="Sign in" onClick={() => openSignIn()}>
                  <PersonGlyph />
                </button>
              ))}
            {brand.customerAccounts && (
              <Link href="/wishlist" className={`${styles.iconButton} ${styles.hideOnPhone}`} aria-label="Wishlist">
                <HeartGlyph />
              </Link>
            )}
            <button
              type="button"
              className={styles.iconButton}
              data-cart-trigger
              aria-label={itemCount > 0 ? `Bag, ${itemCount} items` : 'Bag'}
              onClick={openCartDrawer}>
              <BagGlyph />
              {itemCount > 0 && (
                <span className={styles.badge} aria-hidden="true">
                  {itemCount > 99 ? '99+' : itemCount}
                </span>
              )}
            </button>
          </div>
        </div>

        {searchOpen && (
          <form className={styles.searchRow} role="search" onSubmit={search}>
            <SearchGlyph size={18} />
            <input
              type="search"
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder={`Search ${brand.name}`}
              aria-label="Search products"
              autoFocus
            />
            <button type="submit">Search</button>
          </form>
        )}
      </header>

      <div className={styles.drawerBackdrop} data-open={menuOpen} onClick={() => setMenuOpen(false)} aria-hidden="true" />
      <aside className={styles.drawer} data-open={menuOpen} aria-label="Menu" aria-hidden={!menuOpen} inert={!menuOpen}>
        <div className={styles.drawerTop}>
          <span className={styles.drawerTitle}>{brand.name}</span>
          <button type="button" className={styles.iconButton} aria-label="Close menu" onClick={() => setMenuOpen(false)}>
            <CloseGlyph />
          </button>
        </div>
        <ul className={styles.drawerLinks}>
          {links.map(link => (
            <li key={link.href + link.label}>
              <Link href={link.href}>{link.label}</Link>
            </li>
          ))}
        </ul>
        <ul className={styles.drawerMinor}>
          <li>
            {user ? <Link href="/account">My account</Link> : <button type="button" onClick={() => { setMenuOpen(false); openSignIn(); }}>Sign in</button>}
          </li>
          <li><Link href="/wishlist">Wishlist</Link></li>
          <li><Link href="/track-order">Track an order</Link></li>
          <li><Link href="/contact">Contact us</Link></li>
        </ul>
      </aside>
    </>
  );
}
