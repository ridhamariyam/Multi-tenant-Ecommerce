/**
 * The Slyd starter: what every client store on Classic (Basic's template)
 * starts with. Slyd's layout, palette and pictures (public/slyd-demo/), but
 * the store's own name, logo, categories, announcement, products and footer,
 * and no promises about delivery, exchanges or payment that the store may not
 * offer. Each client is then refined in clientTemplates.ts, for that store
 * only.
 */
import { CLIENT_TEMPLATES } from './clientTemplates';
import type { SizeDemo } from './sizeDemo';
import { SLYD_DEMO } from './slydDemo';

const A = '/slyd-demo';
const SHOP = '/products';
const NEW = '/products?sort=newest';

export function slydStarter(name: string): SizeDemo {
  return {
    name,
    // Slyd's navy, but the store's logo is shown as it is (not turned white).
    accent: SLYD_DEMO.accent ? { ...SLYD_DEMO.accent, whiteLogo: false } : undefined,
    // No logo, nav or promo: the header uses the store's logo, categories and announcement.
    header: { region: '', searchPlaceholder: 'Search products...' },
    home: [
      { kind: 'hero_video', video: `${A}/hero-1.mp4`, poster: `${A}/hero-1-poster.jpg`, mobile: `${A}/hero-1-poster.jpg`, href: SHOP, cta: 'Shop Now' },
      { kind: 'products', title: 'New In', products: [], fromStore: 12 },
      { kind: 'image_banner', picture: { src: `${A}/hero-2-poster.jpg`, mobile: null, alt: name }, href: SHOP },
      {
        kind: 'banner_grid',
        columns: 2,
        items: [
          { picture: { src: `${A}/shirt-2-a.jpg`, mobile: null, alt: 'New in' }, title: 'New In', href: NEW, cta: 'Shop Now' },
          { picture: { src: `${A}/top-1-c.jpg`, mobile: null, alt: 'Shop all' }, title: 'Shop All', href: SHOP, cta: 'Shop Now' },
        ],
      },
      { kind: 'hero_video', video: `${A}/hero-3.mp4`, poster: `${A}/hero-3-poster.jpg`, mobile: `${A}/hero-3-poster.jpg`, href: SHOP, cta: 'Shop Now' },
    ],
    // No footer: the store's own (contact details, socials, policies from its CMS).
  };
}

/** This store's Classic content: the starter, with its own refinements applied if it has any. */
export function storeTemplate(store: { slug: string; subdomain?: string | null; name: string }): SizeDemo {
  const starter = slydStarter(store.name);
  const key = [store.slug, store.subdomain].find(k => k && Object.hasOwn(CLIENT_TEMPLATES, k));
  const refine = key ? CLIENT_TEMPLATES[key] : undefined;
  return refine ? refine(starter) : starter;
}
