'use client';

import Link from 'next/link';
import { type ReactNode, useRef } from 'react';

import styles from './Home.module.css';
import { SliderChevron } from './icons';

/**
 * size.co.uk's carousels loop (Embla): the arrows are always live, and going
 * past either end wraps round. Here: a scroll-snap track, moved one screen of
 * slides at a time.
 */
function useLoopingTrack() {
  const ref = useRef<HTMLUListElement>(null);
  const move = (direction: 1 | -1) => {
    const el = ref.current;
    if (!el) return;
    const max = el.scrollWidth - el.clientWidth;
    const atEnd = el.scrollLeft >= max - 2;
    const atStart = el.scrollLeft <= 2;
    let left = el.scrollLeft + direction * el.clientWidth;
    if (direction === 1 && atEnd) left = 0;
    if (direction === -1 && atStart) left = max;
    el.scrollTo({ left, behavior: 'smooth' });
  };
  return { ref, move };
}

/** Content cards: portrait tiles, white chevrons over the row's edges. */
export function CardsCarousel({ label, children }: { label: string; children: ReactNode }) {
  const { ref, move } = useLoopingTrack();
  return (
    <section className={`${styles.row} ${styles.cards}`} aria-label={label}>
      <div className={styles.carousel}>
        <div className={styles.viewport}>
          <ul ref={ref} className={styles.track}>
            {children}
          </ul>
        </div>
        <button type="button" className={`${styles.cardArrow} ${styles.cardArrowPrev}`} aria-label="Previous slide" onClick={() => move(-1)}>
          <SliderChevron direction="left" />
        </button>
        <button type="button" className={`${styles.cardArrow} ${styles.cardArrowNext}`} aria-label="Next slide" onClick={() => move(1)}>
          <SliderChevron direction="right" />
        </button>
      </div>
    </section>
  );
}

/** Products carousel: light heading left, two small chevrons right. */
export function ProductsCarousel({
  title,
  link,
  layout = 'carousel',
  children,
}: {
  title: string;
  link?: string | null;
  layout?: 'carousel' | 'grid';
  children: ReactNode;
}) {
  const { ref, move } = useLoopingTrack();
  const carousel = layout === 'carousel';
  return (
    <section className={`${styles.row} ${styles.products}`}>
      <div className={`${styles.productsHead} ${link ? styles.productsHeadWide : ''}`}>
        <h2 className={styles.heading}>{title}</h2>
        <div className={styles.productsTools}>
          {link && (
            <Link href={link} className={styles.productsLink}>
              View All
            </Link>
          )}
          {carousel && (
            <div className={styles.productsArrows}>
              <button type="button" className={styles.productArrow} aria-label={`Previous slide, ${title}`} onClick={() => move(-1)}>
                <SliderChevron direction="left" />
              </button>
              <button type="button" className={styles.productArrow} aria-label={`Next slide, ${title}`} onClick={() => move(1)}>
                <SliderChevron direction="right" />
              </button>
            </div>
          )}
        </div>
      </div>
      {carousel ? (
        <div className={styles.viewport}>
          <ul ref={ref} className={styles.track} aria-label={title}>
            {children}
          </ul>
        </div>
      ) : (
        <ul className={styles.productsGrid} aria-label={title}>
          {children}
        </ul>
      )}
    </section>
  );
}
