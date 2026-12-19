'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { type FormEvent, useEffect, useRef, useState } from 'react';

import { useAuth } from '@/context/AuthContext';
import { useBrand } from '@/context/BrandContext';
import { useCart } from '@/context/CartContext';
import { useSignInModal } from '@/context/SignInModalContext';
import { mediaUrl } from '@/lib/media';
import type { ClassicHeaderDemo, DemoNavLink } from '@/lib/storefront/sizeDemo';

import { BagGlyph, CloseGlyph, HeartGlyph, MenuGlyph, PersonGlyph, SearchGlyph } from '../theme/icons';
import styles from './Classic.module.css';
import { ChevronGlyph, UkFlag } from './glyphs';

const ROTATE_MS = 5000;

type PromoMessage = { text: string; link: string | null };

/**
 * Classic's promo bar: messages rotate every 5s with ‹ › arrows (paused on
 * hover and for reduced motion). A store's announcement gives the messages,
 * "|" between them; a region label may sit at the right.
 */
function PromoBar({ messages, region }: { messages: PromoMessage[]; region?: string }) {
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const count = messages.length;

  useEffect(() => {
    if (count < 2 || paused) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const timer = window.setInterval(() => setIndex(i => (i + 1) % count), ROTATE_MS);
    return () => window.clearInterval(timer);
  }, [count, paused]);

  if (count === 0) return null;
  const { text: message, link } = messages[index % count];

  return (
    <div
      className={styles.promo}
      role="region"
      aria-label="Announcement"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}>
      <div className={styles.promoInner}>
        {count > 1 && (
          <button type="button" className={styles.promoArrow} aria-label="Previous message" onClick={() => setIndex(i => (i - 1 + count) % count)}>
            <ChevronGlyph direction="left" />
          </button>
        )}
        <p className={styles.promoMessage} aria-live="polite">
          {link ? <Link href={link}>{message}</Link> : message}
        </p>
        {count > 1 && (
          <button type="button" className={styles.promoArrow} aria-label="Next message" onClick={() => setIndex(i => (i + 1) % count)}>
            <ChevronGlyph />
          </button>
        )}
        {region && (
          <span className={styles.promoRegion}>
            <UkFlag /> {region} <ChevronGlyph size={12} direction="down" />
          </span>
        )}
      </div>
    </div>
  );
}

/**
 * Classic's header (size.co.uk): orange promo bar, a dark row with the logo,
 * a white search pill and account/wishlist/bag, then a centred category row.
 * Below 640px the search is an icon that opens the pill under the logo; below 1024px the links move to a drawer.
 * Not sticky, like the original.
 */
export default function ClassicHeader({ demo = null }: { demo?: ClassicHeaderDemo | null }) {
  const brand = useBrand();
  const { itemCount, openCartDrawer } = useCart();
  const { user } = useAuth();
  const { openSignIn } = useSignInModal();
  const router = useRouter();
  const path = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [query, setQuery] = useState('');
  // Phones show a search icon; tapping it opens the search pill under the logo.
  const [searchOpen, setSearchOpen] = useState(false);
  const searchInputRef = useRef<HTMLInputElement>(null);
  const [logoFailed, setLogoFailed] = useState(false);
  const logoRef = useRef<HTMLImageElement>(null);

  // A logo that failed before hydration never fires onError: check once mounted.
  useEffect(() => {
    const img = logoRef.current;
    if (img && img.complete && img.naturalWidth === 0) setLogoFailed(true);
  }, []);

  useEffect(() => {
    setMenuOpen(false);
    setSearchOpen(false);
  }, [path]);

  useEffect(() => {
    if (searchOpen) searchInputRef.current?.focus();
  }, [searchOpen]);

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

  const links: DemoNavLink[] = demo?.nav ?? [
    { label: 'New In', href: '/products?sort=newest' },
    ...brand.navCategories.slice(0, 6).map(c => ({ label: c.name, href: c.href })),
    { label: 'Shop All', href: '/products' },
  ];
  const announcement = brand.site?.announcement ?? null;
  // A template's promo bar (a client store's already holds its dashboard messages), else the
  // store's messages from Site settings, else its single announcement split at "|".
  const promo: PromoMessage[] =
    demo?.promo ??
    brand.site?.announcementMessages ??
    (announcement
      ? announcement.text.split('|').map(text => ({ text: text.trim(), link: announcement.link })).filter(m => m.text)
      : []);
  const logo = demo?.logo ?? mediaUrl(brand.logoUrl);
  const logoAlt = demo?.logoAlt ?? brand.name;

  return (
    <div className={styles.root}>
      {promo.length > 0 && <PromoBar messages={promo} region={demo?.region} />}
      <header className={styles.header} data-storefront-header>
        <div className={styles.headerMain}>
          <div className={styles.brandRow}>
            <button
              type="button"
              className={`${styles.iconButton} ${styles.menuButton}`}
              aria-label="Open menu"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen(true)}>
              <MenuGlyph size={22} />
            </button>
            <Link href="/" className={styles.logo} aria-label={`${logoAlt} home`}>
              {logo && !logoFailed ? (
                // eslint-disable-next-line @next/next/no-img-element -- per-brand upload, any size
                <img ref={logoRef} src={logo} alt={logoAlt} className={styles.logoImage} onError={() => setLogoFailed(true)} />
              ) : (
                <span className={styles.logoText}>{brand.name}</span>
              )}
            </Link>
          </div>

          <form className={styles.search} role="search" id="classic-search" data-open={searchOpen} onSubmit={search}>
            <SearchGlyph size={16} />
            <input
              ref={searchInputRef}
              type="search"
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder={demo?.searchPlaceholder ?? 'Search products and brands...'}
              aria-label="Search products"
              onKeyDown={event => event.key === 'Escape' && setSearchOpen(false)}
            />
          </form>

          <div className={styles.actions}>
            {demo?.locale && <span className={`${styles.locale} ${styles.hideOnPhone}`}>{demo.locale}</span>}
            <button
              type="button"
              className={`${styles.iconButton} ${styles.showOnPhone}`}
              aria-label={searchOpen ? 'Close search' : 'Search'}
              aria-expanded={searchOpen}
              aria-controls="classic-search"
              onClick={() => setSearchOpen(open => !open)}>
              {searchOpen ? <CloseGlyph /> : <SearchGlyph size={20} />}
            </button>
            {/* Basic stores take guest orders only: no sign-in, account or wishlist. */}
            {brand.customerAccounts &&
              (user ? (
                <Link href="/account" className={`${styles.iconButton} ${styles.hideOnPhone}`} aria-label="My account">
                  <PersonGlyph size={20} />
                </Link>
              ) : (
                <button type="button" className={`${styles.iconButton} ${styles.hideOnPhone}`} aria-label="Sign in" onClick={() => openSignIn()}>
                  <PersonGlyph size={20} />
                </button>
              ))}
            {brand.customerAccounts && (
              <Link href="/wishlist" className={styles.iconButton} aria-label="Wishlist">
                <HeartGlyph size={20} />
              </Link>
            )}
            <button
              type="button"
              className={styles.iconButton}
              data-cart-trigger
              aria-label={itemCount > 0 ? `Bag, ${itemCount} items` : 'Bag'}
              onClick={openCartDrawer}>
              <BagGlyph size={20} />
              {itemCount > 0 && (
                <span className={styles.bagCount} aria-hidden="true">
                  {itemCount > 99 ? '99+' : itemCount}
                </span>
              )}
            </button>
          </div>
        </div>

        <nav className={styles.nav} aria-label="Main">
          <ul>
            {links.map(link => (
              <li key={link.href + link.label} className={link.children?.length ? styles.navItemMenu : undefined}>
                <Link
                  href={link.href}
                  className={styles.navLink}
                  data-highlight={link.highlight || undefined}
                  aria-current={path === link.href ? 'page' : undefined}>
                  {link.label}
                  {link.children?.length ? <ChevronGlyph size={12} direction="down" /> : null}
                </Link>
                {link.children?.length ? (
                  <ul className={styles.navMenu} aria-label={link.label}>
                    {link.children.map(child => (
                      <li key={child.href}>
                        <Link href={child.href}>{child.label}</Link>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ul>
        </nav>
      </header>

      <div className={styles.drawerBackdrop} data-open={menuOpen} onClick={() => setMenuOpen(false)} aria-hidden="true" />
      <aside className={styles.drawer} data-open={menuOpen} aria-label="Menu" aria-hidden={!menuOpen} inert={!menuOpen}>
        <div className={styles.drawerTop}>
          <span>{brand.name}</span>
          <button type="button" className={styles.iconButton} aria-label="Close menu" onClick={() => setMenuOpen(false)}>
            <CloseGlyph />
          </button>
        </div>
        <ul className={styles.drawerLinks}>
          {links.flatMap(link => [
            <li key={link.href + link.label}>
              <Link href={link.href} data-highlight={link.highlight || undefined}>{link.label}</Link>
            </li>,
            ...(link.children ?? []).map(child => (
              <li key={`${link.label}-${child.href}`} className={styles.drawerChild}>
                <Link href={child.href}>{child.label}</Link>
              </li>
            )),
          ])}
        </ul>
        <ul className={styles.drawerMinor}>
          {brand.customerAccounts && (
            <li>
              {user ? (
                <Link href="/account">My account</Link>
              ) : (
                <button type="button" onClick={() => { setMenuOpen(false); openSignIn(); }}>
                  Sign in
                </button>
              )}
            </li>
          )}
          {brand.customerAccounts && <li><Link href="/wishlist">Wishlist</Link></li>}
          <li><Link href="/track-order">Track my order</Link></li>
          <li><Link href="/contact">Contact us</Link></li>
        </ul>
      </aside>
    </div>
  );
}
