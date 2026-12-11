'use client';

import Link from 'next/link';
import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react';

import styles from './Home.module.css';

/** Size's hero autoplay (Embla autoPlay="3000"). */
const INTERVAL_MS = 3000;

export interface HeroSlideData {
  /** The picture or video, absolutely filling the slide. */
  media: ReactNode;
  href: string | null;
  heading?: string | null;
  text?: string | null;
  cta?: string | null;
}

/**
 * size.co.uk's hero banner: full bleed, 1920:550 (750:850 on phones), the
 * whole picture a link, a white "Shop Now" pill bottom-left at the gutter.
 * More than one slide: swipe, dots bottom-right, autoplay when asked (paused
 * on hover, focus, a hidden tab and reduced motion).
 */
export function Hero({
  slides,
  autoplay = false,
  tall = false,
  last = false,
}: {
  slides: HeroSlideData[];
  autoplay?: boolean;
  tall?: boolean;
  last?: boolean;
}) {
  const track = useRef<HTMLDivElement>(null);
  const [index, setIndex] = useState(0);
  const [paused, setPaused] = useState(false);
  const count = slides.length;

  const go = useCallback(
    (to: number) => {
      const el = track.current;
      if (el && count > 0) el.scrollTo({ left: ((to + count) % count) * el.clientWidth, behavior: 'smooth' });
    },
    [count],
  );

  useEffect(() => {
    const el = track.current;
    if (!el || count < 2) return;
    const onScroll = () => setIndex(Math.round(el.scrollLeft / Math.max(1, el.clientWidth)));
    el.addEventListener('scroll', onScroll, { passive: true });
    return () => el.removeEventListener('scroll', onScroll);
  }, [count]);

  useEffect(() => {
    if (!autoplay || paused || count < 2) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') go(index + 1);
    }, INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [autoplay, paused, count, index, go]);

  const many = count > 1;
  return (
    <section
      className={`${styles.hero} ${tall ? styles.heroTall : ''} ${last ? styles.heroLast : ''}`}
      aria-roledescription={many ? 'carousel' : undefined}
      aria-label="Featured"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={() => setPaused(false)}>
      <div className={styles.heroTrack} ref={track}>
        {slides.map((slide, i) => (
          <div
            key={i}
            className={styles.heroSlide}
            role={many ? 'group' : undefined}
            aria-roledescription={many ? 'slide' : undefined}
            aria-label={many ? `${i + 1} of ${count}` : undefined}>
            <div className={styles.heroMedia}>{slide.media}</div>
            {slide.href && <Link href={slide.href} className={styles.heroLink} aria-label={slide.cta || slide.heading || 'Shop Now'} tabIndex={slide.cta ? -1 : undefined} />}
            {(slide.heading || slide.text || (slide.cta && slide.href)) && (
              <div className={styles.heroContent}>
                {slide.heading && <p className={styles.heroHeading}>{slide.heading}</p>}
                {slide.text && <p className={styles.heroText}>{slide.text}</p>}
                {slide.cta && slide.href && (
                  <Link href={slide.href} className={`${styles.pill} ${styles.pillLight}`}>
                    <span>{slide.cta}</span>
                  </Link>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
      {many && (
        <div className={styles.heroDots}>
          {slides.map((_, i) => (
            <button key={i} type="button" aria-label={`Show slide ${i + 1}`} aria-current={i === index ? 'true' : undefined} onClick={() => go(i)} />
          ))}
        </div>
      )}
    </section>
  );
}
