/**
 * The Slyd starter: what every client store on Classic (Basic's template)
 * starts with. The demo store's Slyd template (SIZE_DEMO in sizeDemo.ts),
 * block for block and in its palette, but with the store's own name, logo,
 * categories, announcement, products and footer, Slyd's own pictures
 * (public/slyd-demo/) in place of the reference's, and no promises about
 * delivery, returns, discounts or an app that the store may not offer. Each
 * client is then refined in clientTemplates.ts, for that store only.
 */
import { CLIENT_TEMPLATES } from './clientTemplates';
import type { SizeDemo } from './sizeDemo';

const A = '/slyd-demo';
const SHOP = '/products';
const NEW = '/products?sort=newest';

const pic = (file: string, alt: string, mobile: string | null = null) => ({ src: `${A}/${file}`, mobile: mobile && `${A}/${mobile}`, alt });

export function slydStarter(name: string): SizeDemo {
  return {
    name,
    // No logo, nav or promo: the header uses the store's logo, categories and announcement.
    header: { region: '', searchPlaceholder: 'Search products...' },
    home: [
      { kind: 'hero_image', picture: pic('hero-1-poster.jpg', name), href: SHOP, cta: 'Shop Now' },
      { kind: 'image_banner', picture: pic('hero-2-poster.jpg', name), href: SHOP },
      {
        kind: 'cards',
        title: 'Shop the edit',
        cards: ['shirt-1-a', 'top-1-a', 'shirt-2-a', 'dress-1-a', 'shirt-1-c', 'top-1-b', 'shirt-2-b', 'top-1-c', 'shirt-2-c', 'shirt-1-b'].map(
          file => ({ image: `${A}/${file}.jpg`, href: SHOP, alt: `Shop ${name}` }),
        ),
      },
      // The store's newest products, 16 a row: the first row gets the newest, the second the next ones.
      { kind: 'products', title: 'New In', products: [], fromStore: 16 },
      { kind: 'products', title: 'More to Shop', products: [], fromStore: 16 },
      { kind: 'image_banner', picture: pic('hero-3-poster.jpg', name), href: NEW },
      {
        kind: 'banner_grid',
        columns: 3,
        items: [
          { picture: pic('shirt-1-c.jpg', 'New in'), title: 'New In', href: NEW, cta: 'Shop Now' },
          { picture: pic('top-1-c.jpg', 'Shop all'), title: 'Shop All', href: SHOP, cta: 'Shop Now' },
          { picture: pic('dress-1-a.jpg', 'Explore'), title: 'Explore', href: SHOP, cta: 'Shop Now' },
        ],
      },
      { kind: 'image_banner', picture: pic('hero-1-poster.jpg', name), href: SHOP },
      {
        kind: 'banner_grid',
        columns: 2,
        items: [
          { picture: pic('shirt-2-a.jpg', 'New in'), title: 'New In', href: NEW, cta: 'Shop Now' },
          { picture: pic('top-1-a.jpg', 'Shop all'), title: 'Shop All', href: SHOP, cta: 'Shop Now' },
        ],
      },
      { kind: 'hero_video', video: `${A}/hero-3.mp4`, poster: `${A}/hero-3-poster.jpg`, mobile: `${A}/hero-3-poster.jpg`, href: SHOP, cta: 'Shop Now' },
      // No app band: a store has no app unless it says so.
    ],
    // No footer: the store's own, in Slyd's layout (contact details, socials, policies from its CMS).
  };
}

/** This store's Classic content: the starter, with its own refinements applied if it has any. */
export function storeTemplate(store: { slug: string; subdomain?: string | null; name: string }): SizeDemo {
  const starter = slydStarter(store.name);
  const key = [store.slug, store.subdomain].find(k => k && Object.hasOwn(CLIENT_TEMPLATES, k));
  const refine = key ? CLIENT_TEMPLATES[key] : undefined;
  return refine ? refine(starter) : starter;
}
