'use client';

import Link from 'next/link';
import { type ReactNode, useCallback, useEffect, useRef, useState } from 'react';

import styles from './Classic.module.css';
import { ChevronGlyph } from './glyphs';

/** Scroll a track by one screen of cards, and know whether it can go further. */
function useTrack() {
  const ref = useRef<HTMLUListElement>(null);
  const [edges, setEdges] = useState({ start: true, end: false });

  const measure = useCallback(() => {
    const el = ref.current;
    if (!el) return;
    setEdges({ start: el.scrollLeft <= 2, end: el.scrollLeft + el.clientWidth >= el.scrollWidth - 2 });
  }, []);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    measure();
    el.addEventListener('scroll', measure, { passive: true });
    window.addEventListener('resize', measure);
    return () => {
      el.removeEventListener('scroll', measure);
      window.removeEventListener('resize', measure);
    };
  }, [measure]);

  const move = (direction: 1 | -1) => {
    const el = ref.current;
    if (el) el.scrollBy({ left: direction * el.clientWidth, behavior: 'smooth' });
  };
  return { ref, edges, move };
}

/** Size's products carousel: title left, ‹ › right, cards scrolling sideways. */
export function ProductRow({
  title,
  link,
  layout,
  children,
}: {
  title: string;
  link: string | null;
  layout: 'grid' | 'carousel';
  children: ReactNode;
}) {
  const { ref, edges, move } = useTrack();
  const carousel = layout === 'carousel';
  return (
    <section className={styles.products}>
      <div className={styles.sectionHead}>
        <h2 className={styles.sectionTitle}>{title}</h2>
        <div className={styles.sectionTools}>
          {link && (
            <Link href={link} className={styles.sectionLink}>
              View All
            </Link>
          )}
          {carousel && (
            <div className={styles.arrows}>
              <button type="button" className={styles.arrow} aria-label={`Previous ${title}`} disabled={edges.start} onClick={() => move(-1)}>
                <ChevronGlyph direction="left" />
              </button>
              <button type="button" className={styles.arrow} aria-label={`More ${title}`} disabled={edges.end} onClick={() => move(1)}>
                <ChevronGlyph />
              </button>
            </div>
          )}
        </div>
      </div>
      <ul ref={ref} className={carousel ? `${styles.track} ${styles.productsTrack}` : styles.productsGrid} aria-label={title}>
        {children}
      </ul>
    </section>
  );
}

/** Size's content cards: portrait tiles with arrows over the row. */
export function CardRow({ title, children }: { title: string; children: ReactNode }) {
  const { ref, edges, move } = useTrack();
  return (
    <section className={styles.cards} aria-label={title}>
      <h2 className={styles.visuallyHidden}>{title}</h2>
      <div className={styles.cardsFrame}>
        <ul ref={ref} className={`${styles.track} ${styles.cardsTrack}`}>
          {children}
        </ul>
        {!edges.start && (
          <button type="button" className={`${styles.cardsArrow} ${styles.cardsPrev}`} aria-label="Previous categories" onClick={() => move(-1)}>
            <ChevronGlyph direction="left" size={20} />
          </button>
        )}
        {!edges.end && (
          <button type="button" className={`${styles.cardsArrow} ${styles.cardsNext}`} aria-label="More categories" onClick={() => move(1)}>
            <ChevronGlyph size={20} />
          </button>
        )}
      </div>
    </section>
  );
}
