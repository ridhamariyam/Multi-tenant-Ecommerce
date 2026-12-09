'use client';

import { useEffect, useRef } from 'react';

import type { HomeBanner } from '@/lib/storefront/home';

/**
 * A hero slide's picture, and its video when the banner has one.
 *
 * The picture is always there (it is the video's poster, and what shows for
 * reduced motion or while the video loads). The video is muted, loops, plays
 * inline and only starts when the shopper hasn't asked for reduced motion.
 * It sits over the picture, filling the slide, framed towards the top so
 * faces aren't cut off on wide screens.
 */
export default function HeroMedia({ banner, eager }: { banner: HomeBanner; eager: boolean }) {
  const video = useRef<HTMLVideoElement>(null);

  useEffect(() => {
    const el = video.current;
    if (!el || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    el.play().catch(() => {
      // Autoplay refused (data saver, low power): the poster stays.
    });
  }, [banner.video]);

  return (
    <>
      <picture>
        {banner.mobileImage && <source media="(max-width: 640px)" srcSet={banner.mobileImage} />}
        <img src={banner.image} alt={banner.alt} loading={eager ? 'eager' : 'lazy'} fetchPriority={eager ? 'high' : undefined} />
      </picture>
      {banner.video && (
        <video
          ref={video}
          src={banner.video}
          poster={banner.image}
          muted
          loop
          playsInline
          preload={eager ? 'auto' : 'metadata'}
          aria-hidden="true"
          style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', objectPosition: '50% 25%' }}
        />
      )}
    </>
  );
}
