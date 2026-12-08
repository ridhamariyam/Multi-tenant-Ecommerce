'use client';

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';

import type { HomeBanner } from '@/lib/storefront/home';
import type { HeroSliderSettings } from '@/types/theme';

import { ArrowGlyph } from './icons';
import styles from './Theme.module.css';

const INTERVAL_MS = 6000;

/**
 * The store's banners, one at a time. A horizontal scroll-snap track does the
 * moving (swipe works natively on phones); dots and arrows scroll it. Autoplay
 * pauses on hover, on focus, while the tab is hidden and for anyone who asks
 * for reduced motion.
 */
export default function HeroSlider({ banners, settings }: { banners: HomeBanner[]; settings: HeroSliderSettings }) {
  const track = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const count = banners.length;

  const go = useCallback(
    (to: number) => {
      const el = track.current;
      if (!el || count === 0) return;
      const next = (to + count) % count;
      el.scrollTo({ left: next * el.clientWidth, behavior: 'smooth' });
    },
    [count],
  );

  // Keep the dots in step with swipes.
  useEffect(() => {
    const el = track.current;
    if (!el) return;
    const onScroll = () => setIndex(Math.round(el.scrollLeft / Math.max(1, el.clientWidth)));
    el.addEventListener('scroll', onScroll, { passive: true });
    return () => el.removeEventListener('scroll', onScroll);
  }, []);

  useEffect(() => {
    if (!settings.autoplay || paused || count < 2) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') go(index + 1);
    }, INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [settings.autoplay, paused, count, index, go]);

  return (
    <section
      className={styles.hero}
      data-height={settings.height}
      aria-roledescription="carousel"
      aria-label="Featured"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={() => setPaused(false)}>
      <div className={styles.heroTrack} ref={track}>
        {banners.map((banner, i) => {
          const body = (
            <>
              <picture>
                {banner.mobileImage && <source media="(max-width: 640px)" srcSet={banner.mobileImage} />}
                <img src={banner.image} alt={banner.alt} loading={i === 0 ? 'eager' : 'lazy'} fetchPriority={i === 0 ? 'high' : undefined} />
              </picture>
              {(banner.heading || banner.text || banner.link) && (
                <span className={styles.heroCopy}>
                  {banner.heading && <span className={styles.heroHeading}>{banner.heading}</span>}
                  {banner.text && <span className={styles.heroText}>{banner.text}</span>}
                  {banner.link && <span className={styles.button}>{banner.cta || settings.button_label}</span>}
                </span>
              )}
            </>
          );
          return (
            <div
              key={i}
              className={styles.heroSlide}
              role="group"
              aria-roledescription="slide"
              aria-label={`${i + 1} of ${count}`}>
              {banner.link ? (
                <Link href={banner.link} className={styles.heroLink}>
                  {body}
                </Link>
              ) : (
                body
              )}
            </div>
          );
        })}
      </div>
      {count > 1 && (
        <>
          <button type="button" className={`${styles.heroArrow} ${styles.heroPrev}`} aria-label="Previous banner" onClick={() => go(index - 1)}>
            <ArrowGlyph direction="left" />
          </button>
          <button type="button" className={`${styles.heroArrow} ${styles.heroNext}`} aria-label="Next banner" onClick={() => go(index + 1)}>
            <ArrowGlyph />
          </button>
          <div className={styles.heroDots}>
            {banners.map((_, i) => (
              <button
                key={i}
                type="button"
                aria-label={`Show banner ${i + 1}`}
                aria-current={i === index ? 'true' : undefined}
                onClick={() => go(i)}
              />
            ))}
          </div>
        </>
      )}
    </section>
  );
}
