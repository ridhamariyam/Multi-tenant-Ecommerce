'use client';

import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { type FormEvent, useEffect, useRef, useState } from 'react';

import { useAuth } from '@/context/AuthContext';
import { useBrand } from '@/context/BrandContext';
import { useCart } from '@/context/CartContext';
import { useSignInModal } from '@/context/SignInModalContext';
import { mediaUrl } from '@/lib/media';

import { BagGlyph, CloseGlyph, HeartGlyph, MenuGlyph, PersonGlyph, SearchGlyph } from '../theme/icons';
import styles from './Classic.module.css';
import { ChevronGlyph } from './glyphs';

const ROTATE_MS = 5000;

/**
 * The announcement as Classic's promo bar. "|" separates messages, which then
 * rotate every 5s with ‹ › arrows (paused on hover and for reduced motion).
 */
function PromoBar({ text, link }: { text: string; link: string | null }) {
  const messages = text.split('|').map(m => m.trim()).filter(Boolean);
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
  const message = messages[index % count];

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
      </div>
    </div>
  );
}

/**
 * Classic's header (size.co.uk): orange promo bar, a dark row with the logo,
 * a white search pill and account/wishlist/bag, then a centred category row.
 * Below 1024px the search drops under the logo and the links move to a drawer.
 * Not sticky, like the original.
 */
export default function ClassicHeader() {
  const brand = useBrand();
  const { itemCount, openCartDrawer } = useCart();
  const { user } = useAuth();
  const { openSignIn } = useSignInModal();
  const router = useRouter();
  const path = usePathname();
  const [menuOpen, setMenuOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [logoFailed, setLogoFailed] = useState(false);
  const logoRef = useRef<HTMLImageElement>(null);

  // A logo that failed before hydration never fires onError: check once mounted.
  useEffect(() => {
    const img = logoRef.current;
    if (img && img.complete && img.naturalWidth === 0) setLogoFailed(true);
  }, []);

  useEffect(() => setMenuOpen(false), [path]);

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
    { label: 'New In', href: '/products?sort=newest' },
    ...brand.navCategories.slice(0, 6).map(c => ({ label: c.name, href: c.href })),
    { label: 'Shop All', href: '/products' },
  ];
  const announcement = brand.site?.announcement ?? null;
  const logo = mediaUrl(brand.logoUrl);

  return (
    <div className={styles.root}>
      {announcement && <PromoBar text={announcement.text} link={announcement.link} />}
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
            <Link href="/" className={styles.logo} aria-label={`${brand.name} home`}>
              {logo && !logoFailed ? (
                // eslint-disable-next-line @next/next/no-img-element -- per-brand upload, any size
                <img ref={logoRef} src={logo} alt={brand.name} className={styles.logoImage} onError={() => setLogoFailed(true)} />
              ) : (
                <span className={styles.logoText}>{brand.name}</span>
              )}
            </Link>
          </div>

          <form className={styles.search} role="search" onSubmit={search}>
            <SearchGlyph size={16} />
            <input
              type="search"
              value={query}
              onChange={event => setQuery(event.target.value)}
              placeholder="Search products and brands..."
              aria-label="Search products"
            />
          </form>

          <div className={styles.actions}>
            {user ? (
              <Link href="/account" className={`${styles.iconButton} ${styles.hideOnPhone}`} aria-label="My account">
                <PersonGlyph size={20} />
              </Link>
            ) : (
              <button type="button" className={`${styles.iconButton} ${styles.hideOnPhone}`} aria-label="Sign in" onClick={() => openSignIn()}>
                <PersonGlyph size={20} />
              </button>
            )}
            <Link href="/wishlist" className={styles.iconButton} aria-label="Wishlist">
              <HeartGlyph size={20} />
            </Link>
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
              <li key={link.href + link.label}>
                <Link href={link.href} className={styles.navLink} aria-current={path === link.href ? 'page' : undefined}>
                  {link.label}
                </Link>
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
          {links.map(link => (
            <li key={link.href + link.label}>
              <Link href={link.href}>{link.label}</Link>
            </li>
          ))}
        </ul>
        <ul className={styles.drawerMinor}>
          <li>
            {user ? (
              <Link href="/account">My account</Link>
            ) : (
              <button type="button" onClick={() => { setMenuOpen(false); openSignIn(); }}>
                Sign in
              </button>
            )}
          </li>
          <li><Link href="/wishlist">Wishlist</Link></li>
          <li><Link href="/track-order">Track my order</Link></li>
          <li><Link href="/contact">Contact us</Link></li>
        </ul>
      </aside>
    </div>
  );
}
