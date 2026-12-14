/**
 * Per-client refinements of the Slyd starter (storeTemplate.ts).
 *
 * Keyed by the store's brand slug or its subdomain (either matches). A
 * refinement gets the starter for that store and returns the store's version;
 * it applies to that store only. Client pictures live in
 * public/client-<n>--<Name>/ (web-sized JPGs; originals are not deployed).
 *
 * To refine a new client: add `'<slug>': base => ({ ...base, ... })` here.
 */
import type { SizeDemo } from './sizeDemo';

type Refine = (starter: SizeDemo) => SizeDemo;

const CAMALEON = '/client-1--Cameleonpayyans';

export const CLIENT_TEMPLATES: Record<string, Refine> = {
  // Camaleon Payyans: their own three banners as the opening slideshow.
  camaleonpayyans: base => ({
    ...base,
    home: [
      {
        kind: 'hero_image',
        picture: [
          { src: `${CAMALEON}/banner-1.jpg`, mobile: `${CAMALEON}/banner-1-mobile.jpg`, alt: 'Navy and white check shirt with stone chinos' },
          { src: `${CAMALEON}/banner-2.jpg`, mobile: `${CAMALEON}/banner-2-mobile.jpg`, alt: 'Navy buffalo check shirt with beige trousers' },
          { src: `${CAMALEON}/banner-3.jpg`, mobile: `${CAMALEON}/banner-3-mobile.jpg`, alt: 'Olive plaid flannel shirt, folded on a basketball' },
        ],
        href: '/products',
        cta: 'Shop Now',
      },
      ...base.home.slice(1),
    ],
  }),
};
