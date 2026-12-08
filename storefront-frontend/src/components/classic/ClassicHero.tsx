'use client';

import Link from 'next/link';
import { useCallback, useEffect, useRef, useState } from 'react';

import type { HomeBanner } from '@/lib/storefront/home';
import type { HeroSliderSettings } from '@/types/theme';

import styles from './Classic.module.css';

const INTERVAL_MS = 6000;

/**
 * Size's hero banner: full bleed, the picture covering it, a white "Shop Now"
 * pill bottom-left at the gutter. More than one banner slides (scroll-snap;
 * swipe on phones, dots bottom-right, autoplay when the theme asks, paused on
 * hover/focus/hidden tab/reduced motion).
 */
export default function ClassicHero({ banners, settings }: { banners: HomeBanner[]; settings: HeroSliderSettings }) {
  const track = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const count = banners.length;

  const go = useCallback(
    (to: number) => {
      const el = track.current;
      if (!el || count === 0) return;
      el.scrollTo({ left: ((to + count) % count) * el.clientWidth, behavior: 'smooth' });
    },
    [count],
  );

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
      aria-roledescription={count > 1 ? 'carousel' : undefined}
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
                  {banner.link && <span className={styles.pillLight}>{banner.cta || settings.button_label}</span>}
                </span>
              )}
            </>
          );
          return (
            <div
              key={i}
              className={styles.heroSlide}
              role={count > 1 ? 'group' : undefined}
              aria-roledescription={count > 1 ? 'slide' : undefined}
              aria-label={count > 1 ? `${i + 1} of ${count}` : undefined}>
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
      )}
    </section>
  );
}
