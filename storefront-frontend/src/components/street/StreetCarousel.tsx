'use client';

import Link from 'next/link';
import { Children, type ReactNode, useCallback, useEffect, useRef, useState } from 'react';

import { ChevronLeftIcon, ChevronRightIcon } from '@/app/(storefront)/(home)/home/_components/luxe/Icons';

import styles from './Street.module.css';

/**
 * A titled, horizontally scrolling row (scroll-snap) with previous/next
 * arrows that page by one viewport and grey out at either end.
 */
export default function StreetCarousel({
  title,
  href,
  variant = 'product',
  children,
}: {
  title: string;
  href?: string;
  /** `product`: 4 across on desktop; `spot`: 5 narrower category tiles. */
  variant?: 'product' | 'spot';
  children: ReactNode;
}) {
  const trackRef = useRef<HTMLUListElement>(null);
  const [atStart, setAtStart] = useState(true);
  const [atEnd, setAtEnd] = useState(false);

  const update = useCallback(() => {
    const track = trackRef.current;
    if (!track) return;
    setAtStart(track.scrollLeft <= 2);
    setAtEnd(track.scrollLeft + track.clientWidth >= track.scrollWidth - 2);
  }, []);

  useEffect(() => {
    update();
    window.addEventListener('resize', update);
    return () => window.removeEventListener('resize', update);
  }, [update]);

  const page = (direction: 1 | -1) => {
    const track = trackRef.current;
    if (track) track.scrollBy({ left: direction * track.clientWidth, behavior: 'smooth' });
  };

  const itemClass = `${styles.trackItem} ${variant === 'spot' ? styles.trackItemSpot : ''}`;

  return (
    <section className={`${styles.container} ${styles.section}`} aria-label={title}>
      <div className={styles.sectionHead}>
        <h2 className={styles.sectionTitle}>
          {href ? (
            <Link href={href} className={styles.sectionTitleLink}>
              {title}
            </Link>
          ) : (
            title
          )}
        </h2>
        {!(atStart && atEnd) && (
          <div className={styles.sliderArrows}>
            <button type="button" className={styles.sliderArrow} onClick={() => page(-1)} disabled={atStart} aria-label="Previous">
              <ChevronLeftIcon size={16} />
            </button>
            <button type="button" className={styles.sliderArrow} onClick={() => page(1)} disabled={atEnd} aria-label="Next">
              <ChevronRightIcon size={16} />
            </button>
          </div>
        )}
      </div>
      <ul className={styles.track} ref={trackRef} onScroll={update}>
        {Children.map(children, child => (
          <li className={itemClass}>{child}</li>
        ))}
      </ul>
    </section>
  );
}
