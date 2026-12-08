'use client';

import { type ReactNode, useRef } from 'react';

import { ArrowGlyph } from './icons';
import styles from './Theme.module.css';

/** A row that scrolls sideways (swipe on phones); arrows on larger screens move it a screen at a time. */
export default function Carousel({ label, children }: { label: string; children: ReactNode }) {
  const track = useRef<HTMLDivElement>(null);
  const move = (direction: 1 | -1) => {
    const el = track.current;
    if (el) el.scrollBy({ left: direction * el.clientWidth * 0.9, behavior: 'smooth' });
  };
  return (
    <div className={styles.carousel}>
      <div className={styles.carouselTrack} ref={track} role="list" aria-label={label}>
        {children}
      </div>
      <button type="button" className={`${styles.carouselArrow} ${styles.carouselPrev}`} aria-label="Scroll back" onClick={() => move(-1)}>
        <ArrowGlyph direction="left" size={18} />
      </button>
      <button type="button" className={`${styles.carouselArrow} ${styles.carouselNext}`} aria-label="Scroll forward" onClick={() => move(1)}>
        <ArrowGlyph size={18} />
      </button>
    </div>
  );
}
