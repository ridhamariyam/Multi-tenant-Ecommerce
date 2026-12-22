import Link from 'next/link';
import type { ReactNode } from 'react';
import { preload } from 'react-dom';

import { JsonLd } from '@/lib/seo';

import { Icon, WhatsAppIcon } from './icons';
import { SITE_URL, whatsappLink } from './site';
import s from './site.module.css';

/** The heading block of an inner page, with its breadcrumb trail (and BreadcrumbList data). */
export function PageHead({
  title,
  lead,
  path,
  crumb,
  children,
}: Readonly<{ title: string; lead?: ReactNode; path: string; crumb: string; children?: ReactNode }>) {
  return (
    <header className={`${s.pageHead} ${s.shell}`}>
      <nav aria-label="Breadcrumb" className={s.crumbs}>
        <ol>
          <li>
            <Link href="/">Home</Link>
          </li>
          <li aria-current="page">{crumb}</li>
        </ol>
      </nav>
      <JsonLd
        data={{
          '@context': 'https://schema.org',
          '@type': 'BreadcrumbList',
          itemListElement: [
            { '@type': 'ListItem', position: 1, name: 'Home', item: `${SITE_URL}/` },
            { '@type': 'ListItem', position: 2, name: crumb, item: `${SITE_URL}${path}` },
          ],
        }}
      />
      <h1 className={s.pageH1}>{title}</h1>
      {lead && <p className={s.pageLead}>{lead}</p>}
      {children}
    </header>
  );
}

/** Questions and answers, open one at a time without any script. */
export function Faq({ items }: Readonly<{ items: readonly { q: string; a: string }[] }>) {
  return (
    <div className={s.faq}>
      {items.map(item => (
        <details key={item.q}>
          <summary>{item.q}</summary>
          <p>{item.a}</p>
        </details>
      ))}
    </div>
  );
}

export function faqJsonLd(items: readonly { q: string; a: string }[]) {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: items.map(item => ({ '@type': 'Question', name: item.q, acceptedAnswer: { '@type': 'Answer', text: item.a } })),
  };
}

/** The sign-up link with Basic already chosen. */
export function basicSignupUrl(signupUrl: string): string {
  return `${signupUrl}${signupUrl.includes('?') ? '&' : '?'}plan=basic`;
}

/**
 * The two calls to action used across the site. With `basicUrl` (the home page)
 * the second one is "Start with Basic"; elsewhere it is WhatsApp.
 */
export function MainActions({ demoUrl, basicUrl, light = false }: Readonly<{ demoUrl: string; basicUrl?: string; light?: boolean }>) {
  if (basicUrl) {
    return (
      <div className={s.actions}>
        <a href={basicUrl} className={`${s.btn} ${light ? s.btnLight : s.btnPrimary}`}>
          Start with Basic plan
        </a>
        <a href={demoUrl} className={`${s.btn} ${light ? s.btnGhost : s.btnOutline}`}>
          See the demo store
        </a>
      </div>
    );
  }
  return (
    <div className={s.actions}>
      <a href={demoUrl} className={`${s.btn} ${light ? s.btnLight : s.btnPrimary}`}>
        See the demo store
      </a>
      <a href={whatsappLink()} className={`${s.btn} ${light ? s.btnWaSolid : s.btnWa}`} target="_blank" rel="noopener">
        <WhatsAppIcon />
        Talk to us on WhatsApp
      </a>
    </div>
  );
}

/** The closing band on every page. */
export function FinalCta({
  demoUrl,
  basicUrl,
  title = 'Your store, built for you. Live in about a week.',
}: Readonly<{ demoUrl: string; basicUrl?: string; title?: string }>) {
  return (
    <section className={`${s.section} ${s.sectionNight}`} aria-labelledby="final-cta">
      <div className={`${s.shell} ${s.cta}`}>
        <div>
          <h2 id="final-cta" className={s.h2}>
            {title}
          </h2>
          <p className={s.lead}>Register free. Pay when you’re ready. We build your store in 7 days, and your first month starts the day it goes live.</p>
        </div>
        <div>
          <MainActions demoUrl={demoUrl} basicUrl={basicUrl} light />
          <p className={s.ctaNote}>
            {basicUrl ? (
              <>
                Questions first?{' '}
                <a href={whatsappLink()} target="_blank" rel="noopener" className={s.ctaNoteLink}>
                  WhatsApp us
                </a>{' '}
                in Malayalam or English.
              </>
            ) : (
              'We reply on WhatsApp in Malayalam or English.'
            )}
          </p>
        </div>
      </div>
    </section>
  );
}

export function Tick() {
  return (
    <span className={s.tick} aria-hidden="true">
      <Icon name="check" />
    </span>
  );
}

/** A screenshot in a phone frame. `name` is a file pair in /ecommee/shots (AVIF and WebP). */
export function Phone({
  name,
  alt,
  width,
  height,
  priority = false,
  small = false,
}: Readonly<{ name: string; alt: string; width: number; height: number; priority?: boolean; small?: boolean }>) {
  return (
    <div className={`${s.phone} ${small ? s.phoneSmall : ''}`}>
      <Shot name={name} alt={alt} width={width} height={height} priority={priority} sizes="(min-width: 960px) 290px, 66vw" />
    </div>
  );
}

/** A screenshot in a laptop frame. */
export function Laptop({ name, alt, width, height }: Readonly<{ name: string; alt: string; width: number; height: number }>) {
  return (
    <div className={s.laptop}>
      <div className={s.laptopScreen}>
        <Shot name={name} alt={alt} width={width} height={height} sizes="(min-width: 900px) 560px, 92vw" />
      </div>
      <div className={s.laptopBase} aria-hidden="true" />
    </div>
  );
}

/** AVIF first, WebP for older browsers; each in two widths. Lazy unless it is the hero picture. */
function Shot({
  name,
  alt,
  width,
  height,
  priority,
  sizes,
}: Readonly<{ name: string; alt: string; width: number; height: number; priority?: boolean; sizes: string }>) {
  const set = (ext: string) => `/ecommee/shots/${name}-640.${ext} 640w, /ecommee/shots/${name}-1080.${ext} 1080w`;
  // The hero picture is the page's largest paint: start it from the <head>.
  if (priority) {
    preload(`/ecommee/shots/${name}-640.avif`, {
      as: 'image',
      type: 'image/avif',
      imageSrcSet: set('avif'),
      imageSizes: sizes,
      fetchPriority: 'high',
    });
  }
  return (
    <picture>
      <source type="image/avif" srcSet={set('avif')} sizes={sizes} />
      <source type="image/webp" srcSet={set('webp')} sizes={sizes} />
      <img
        src={`/ecommee/shots/${name}-640.webp`}
        alt={alt}
        width={width}
        height={height}
        loading={priority ? 'eager' : 'lazy'}
        fetchPriority={priority ? 'high' : undefined}
        decoding="async"
      />
    </picture>
  );
}

/**
 * Text the team still has to confirm (legal pages, referral rules). Plain text
 * on the live site; highlighted when the site runs with SHOW_CHECKS=1 for review.
 */
export function Unsure({ children }: Readonly<{ children: ReactNode }>) {
  if (process.env.SHOW_CHECKS !== '1') return <>{children}</>;
  return (
    <mark className={s.check} title="To check">
      {children}
    </mark>
  );
}
