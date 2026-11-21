import type { Metadata } from 'next';

import Markdown from '@/components/Markdown';
import { apiRequest } from '@/lib/api/client';
import { brandName, getBrand } from '@/lib/storefront/brand';

import styles from '../Info.module.css';

type CmsPage = { title: string; body: string; seo_title: string | null; seo_description: string | null };

/** The merchant's own published "about" page (CMS), if any. */
async function merchantAbout(): Promise<CmsPage | null> {
  try {
    return await apiRequest<CmsPage>('/storefront/cms/pages/about', { cache: 'no-store' });
  } catch {
    return null;
  }
}

export async function generateMetadata(): Promise<Metadata> {
  const [page, brand, name] = await Promise.all([merchantAbout(), getBrand(), brandName()]);
  return {
    title: page?.seo_title || 'About',
    alternates: { canonical: '/about' },
    description:
      page?.seo_description ||
      brand?.description ||
      `${name} styles complete looks, head to toe — pick a look, tap a piece, and make it yours.`,
  };
}

export default async function AboutPage() {
  const [page, brand, name] = await Promise.all([merchantAbout(), getBrand(), brandName()]);

  if (page) {
    return (
      <div className={styles.page}>
        <div className={styles.wrap}>
          <p className={styles.kicker}>Our Story</p>
          <h1 className={styles.title}>{page.title}</h1>
          <Markdown source={page.body} className={styles.prose} />
        </div>
      </div>
    );
  }

  return (
    <div className={styles.page}>
      <div className={styles.wrap}>
        <p className={styles.kicker}>Our Story</p>
        <h1 className={styles.title}>Complete looks, styled head to toe.</h1>
        <p className={styles.lead}>
          {brand?.description ||
            `${name} starts with the outfit, not the single piece. Every look is put together in full, so you can see how everything works before you choose what to wear.`}
        </p>
        <div className={styles.body}>
          <h2 className={styles.sectionTitle}>What we make</h2>
          <p>
            Looks built around clean silhouettes and easy layers, styled to wear together and work
            on their own.
          </p>
          <h2 className={styles.sectionTitle}>How it works</h2>
          <p>
            Explore the runway on our home page, open a look, and tap a pin to see each piece. Add
            one piece, or the whole look, to your bag in a couple of clicks.
          </p>
        </div>
      </div>
    </div>
  );
}
