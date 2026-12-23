import Link from 'next/link';
import type { ReactNode } from 'react';

import { Icon, WhatsAppIcon } from './icons';
import MobileMenu from './MobileMenu';
import NavLinks from './NavLinks';
import { startAction } from '../start';
import { LEGAL, NAV, TEAM_EMAIL, WHATSAPP_LABEL, whatsappLink } from './site';
import s from './site.module.css';
import { fontVars } from './fonts';

type Links = readonly { href: string; label: string }[];

/** The Ecommee website's header, main area and footer. */
export default function SiteChrome({
  children,
  consoleUrl,
  signupUrl,
  extraNav = [],
}: Readonly<{
  children: ReactNode;
  consoleUrl: string;
  /** Where a new client creates their account; null while sign-up is closed (WhatsApp only). */
  signupUrl: string | null;
  /** Pages that are on only sometimes (Refer & earn). */
  extraNav?: Links;
}>) {
  const nav: Links = [...NAV, ...extraNav];
  const start = startAction(signupUrl, 'Sign up: create your store');
  const year = new Date().getFullYear();
  return (
    <div className={`${s.site} ${fontVars}`}>
      <a href="#main" className={s.skip}>
        Skip to content
      </a>
      <header className={s.header}>
        <div className={s.headerBar}>
          <Link href="/" className={s.logo} aria-label="Ecommee home">
            {/* eslint-disable-next-line @next/next/no-img-element -- a small SVG, no optimisation needed */}
            <img src="/ecommee/brand/logo.svg" alt="Ecommee" width={163} height={34} />
          </Link>
          <NavLinks links={nav} className={s.nav} />
          <div className={s.headerActions}>
            <a href={consoleUrl} className={s.signIn}>
              Log in
            </a>
            {signupUrl && (
              <a href={signupUrl} className={`${s.btn} ${s.btnPrimary} ${s.btnSmall} ${s.signUp}`}>
                Sign up
              </a>
            )}
            <a
              href={whatsappLink()}
              className={`${s.btn} ${s.btnWaSolid} ${s.btnSmall}`}
              target="_blank"
              rel="noopener"
              aria-label={signupUrl ? 'WhatsApp us' : 'Talk to us on WhatsApp'}
            >
              <WhatsAppIcon />
              <span className={s.waLabel}>
                {signupUrl ? (
                  <>
                    WhatsApp<span className={s.wideOnly}> us</span>
                  </>
                ) : (
                  <>
                    <span className={s.waLong}>Talk to us on </span>WhatsApp
                  </>
                )}
              </span>
            </a>
            <MobileMenu
              className={s.menu}
              summary={
                <summary aria-label="Menu">
                  <Icon name="menu" />
                </summary>
              }
            >
              <div className={s.menuPanel}>
                {nav.map(link => (
                  <Link key={link.href} href={link.href}>
                    {link.label}
                  </Link>
                ))}
                <a href={consoleUrl}>Log in to your dashboard</a>
                <a {...start.link} className={s.menuSignUp}>
                  {start.label}
                </a>
              </div>
            </MobileMenu>
          </div>
        </div>
      </header>

      <main id="main" className={s.main}>
        {children}
      </main>

      <footer className={s.footer}>
        <div className={s.kasavuThin} aria-hidden="true" />
        <div className={s.footerGrid}>
          <div className={s.footerBrand}>
            {/* eslint-disable-next-line @next/next/no-img-element -- a small SVG */}
            <img src="/ecommee/brand/logo-white.svg" alt="Ecommee" width={155} height={32} loading="lazy" />
            <p>Your own online store from ₹699 a month. Made in Kerala for small businesses that sell on Instagram and WhatsApp.</p>
          </div>
          <div className={s.footerCol}>
            <h2>Ecommee</h2>
            <ul>
              {nav.map(link => (
                <li key={link.href}>
                  <Link href={link.href}>{link.label}</Link>
                </li>
              ))}
              <li>
                <Link href="/try">Try Basic with your store</Link>
              </li>
            </ul>
          </div>
          <div className={s.footerCol}>
            <h2>Talk to us</h2>
            <ul>
              <li>
                <a href={whatsappLink()} target="_blank" rel="noopener">
                  WhatsApp <span className={s.nowrap}>{WHATSAPP_LABEL}</span>
                </a>
              </li>
              <li>
                <a href={`mailto:${TEAM_EMAIL}`}>
                  {/* On phones the address breaks before the @, not mid-word. */}
                  {TEAM_EMAIL.split('@')[0]}
                  <wbr />@{TEAM_EMAIL.split('@')[1]}
                </a>
              </li>
            </ul>
          </div>
          <div className={s.footerCol}>
            <h2>Legal</h2>
            <ul>
              {LEGAL.map(link => (
                <li key={link.href}>
                  <Link href={link.href}>{link.label}</Link>
                </li>
              ))}
            </ul>
          </div>
        </div>
        <div className={s.footerBottom}>
          <span>© {year} Ecommee</span>
          <span>Based in Kerala, India</span>
        </div>
      </footer>
    </div>
  );
}
