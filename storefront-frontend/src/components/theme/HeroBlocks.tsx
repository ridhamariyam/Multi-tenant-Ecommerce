import Link from 'next/link';

import type { HomeBanner } from '@/lib/storefront/home';
import type { HeroSliderSettings } from '@/types/theme';

import HeroMedia from './HeroMedia';
import styles from './Theme.module.css';

/**
 * The hero's other layouts. "split": the first two banners side by side (one,
 * full width, when there is only one). "stacked": every banner full width,
 * one under the other, each with its heading and a text link.
 */
export default function HeroBlocks({ banners, settings }: { banners: HomeBanner[]; settings: HeroSliderSettings }) {
  const split = settings.layout === 'split';
  const shown = split ? banners.slice(0, 2) : banners;
  return (
    <section
      className={split ? styles.heroSplit : styles.heroStack}
      data-height={settings.height}
      data-count={shown.length}
      aria-label="Featured">
      {shown.map((banner, i) => {
        const copy = (banner.heading || banner.text || banner.link) && (
          <span className={styles.heroBlockCopy}>
            {banner.heading && <span className={styles.heroBlockHeading}>{banner.heading}</span>}
            {banner.text && <span className={styles.heroBlockText}>{banner.text}</span>}
            {banner.link && <span className={styles.heroBlockCta}>{banner.cta || settings.button_label}</span>}
          </span>
        );
        const body = (
          <>
            <HeroMedia banner={banner} eager={i === 0} />
            {copy}
          </>
        );
        return (
          <div key={i} className={styles.heroBlock}>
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
    </section>
  );
}
