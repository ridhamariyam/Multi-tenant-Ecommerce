import { DEMO_STORE_SLUG } from './slydDemo';
import { storeTemplate } from '@/clients/shared/storeTemplate';


const A = '/size-demo';

export interface DemoLink {
  label: string;
  href: string;
  /**
   * A client store's footer line filled from its dashboard (Store details): the label
   * and link come from that setting, and the line is left out when it is blank.
   * `line` picks one line of the address (0 or 1; see addressLines in siteContent.ts).
   */
  contact?: 'whatsapp' | 'phone' | 'email' | 'address';
  line?: number;
}

export interface DemoProduct {
  id: string;
  href: string;
  brand: string;
  name: string;
  price: string;
  image: string;
  hover: string;
  badge: string | null;
  /** Colourway swatches (the first is this product); omitted: front and side photo. */
  swatches?: string[];
}

export interface DemoPicture {
  src: string;
  mobile: string | null;
  alt: string;
}

export type DemoBlock =
  | { kind: 'hero_video'; video: string; poster: string; mobile: string; href: string; cta: string }
  /** `heading`/`text`: words over the picture (left out: the picture alone). */
  | { kind: 'hero_image'; picture: DemoPicture | DemoPicture[]; href: string; cta: string; heading?: string; text?: string }
  /** Pictures with their words baked in; a card with a label gets it drawn over the picture. `fromStore`: fill with up to that many of the store's own categories (a store with none keeps these cards). */
  /** A card without `image` is a text card: its `label` on the store's colour (until there's a photo). */
  | { kind: 'cards'; title: string; cards: { image?: string; href: string; alt: string; label?: string }[]; fromStore?: number }
  /** `maxWidth`: at most that many px wide, centred (a tall poster); left out: the full row. */
  /** `band`: a colour; the picture sits centred in a band of it as tall as a grain_banner, on every screen. */
  | { kind: 'image_banner'; picture: DemoPicture; href: string | null; maxWidth?: number; cta?: string; ctaOver?: boolean; band?: string }
  | { kind: 'text_banner'; tone: 'dark' | 'light'; eyebrow: string; title: string; text: string; href: string | null; cta: string | null }
  /**
   * The brands a store carries: a centred heading over a grid of logo cards. `href` only when that brand has
   * products in the store (no links to empty pages). `width`/`height`: the logo file's size (no layout shift).
   */
  | {
      kind: 'brands';
      eyebrow: string;
      title: string;
      text: string;
      brands: { name: string; logo: string; width: number; height: number; href?: string }[];
    }
  /** A slim campaign banner of real text: big heading and one uppercase line, centred on a fine-grain background colour. */
  | { kind: 'grain_banner'; background: string; title: string; text: string; href: string | null }
  /** A strip of real text: a title and line on the left, then short columns (a small label over a few big lines), with dividers. */
  | { kind: 'info_strip'; title: string; text: string; columns: { label: string; lines: string[]; foot?: { label: string; lines: string[] } }[]; href: string | null }
  /** `fromStore`: filled at render with up to that many of the store's newest products (and dropped if it has none). */
  | { kind: 'products'; title: string; products: DemoProduct[]; fromStore?: number; link?: string }
  | { kind: 'banner_grid'; columns: 2 | 3; items: { picture: DemoPicture; title: string; href: string; cta: string }[] }
  | { kind: 'app_band'; title: string; badges: { src: string; alt: string; href: string }[] };

/** Header content; a field left out falls back to the store's own (logo, categories, announcement). */
export interface ClassicHeaderDemo {
  logo?: string;
  logoAlt?: string;
  promo?: { text: string; link: string | null }[];
  region: string;
  nav?: DemoLink[];
  searchPlaceholder: string;
}

export interface ClassicFooterDemo {
  columns: { title: string; links: DemoLink[] }[];
  pitchLead: string;
  pitchStrong: string;
  copy: string;
  privacyLabel: string;
  /** Empty: no email box (a store that doesn't send a newsletter). */
  emailPlaceholder: string;
  /** A review-site score; leave null unless the store really has one. */
  rating: { score: string; reviews: string } | null;
  /** `href` left out: the icon links nowhere (the demo). */
  socials: { network: 'facebook' | 'instagram' | 'tiktok' | 'youtube'; label: string; href?: string }[];
  copyright: string;
  region: string;
  payments: { src: string; alt: string }[];
  /** A small mark before the copyright line; left out, none. */
  logo?: { src: string; alt: string };
  /** A client store: a small "Store by Ecommee" line beside the copyright. Left out (the demo): none. */
  credit?: boolean;
  /** A client store's WhatsApp number: the floating "chat with us" button on every page but checkout. */
  whatsapp?: string;
}

export interface SizeDemo {
  /** The store name the demo shows (page title, hidden h1). */
  name: string;
  /**
   * Overrides Classic's palette: the accent (promo bar, app band, bag count)
   * and its text, the dark colour (header, footer, stickers, button hovers),
   * and whether the logo picture is drawn white (for a dark header).
   */
  accent?: { bg: string; ink: string; band: string; dark: string; whiteLogo: boolean };
  header: ClassicHeaderDemo;
  home: DemoBlock[];
  /** Left out: the store's own footer (its contact details, socials and policies). */
  footer?: ClassicFooterDemo;
  /**
   * The retail look (white header, coloured nav bar and footer, grey product
   * cards, 6px corners) in this palette, on every page of the store. Left out:
   * Classic as it is.
   */
  skin?: RetailSkin;
  /**
   * What the checkout promises beside the order summary (delivery, payment,
   * returns, help): only what is true of this shop. Left out: Classic's own list.
   */
  checkoutPromises?: CheckoutPromise[];
}

export interface CheckoutPromise {
  icon: 'truck' | 'return' | 'shield' | 'support';
  title: string;
  text: string;
}

export interface RetailSkin {
  primary: string;
  dark: string;
  accent: string;
  hover: string;
  card: string;
  text: string;
  muted: string;
  line: string;
}

const SHOP = '/products';
const NEW = '/products?sort=newest';

const product = (
  id: string,
  brand: string,
  name: string,
  price: string,
  badge: string | null,
  swatches: string[],
): DemoProduct => ({
  id,
  href: SHOP,
  brand,
  name,
  price,
  image: `${A}/products/${id}-a.jpg`,
  hover: `${A}/products/${id}-b.jpg`,
  badge,
  swatches: swatches.map(file => `${A}/${file}`),
});

/** A clothing piece; some have no side photo on size?, so hover shows the front again. */
const clothing = (
  id: string,
  brand: string,
  name: string,
  price: string,
  badge: string | null,
  swatches: string[],
  hasSide = true,
): DemoProduct => ({
  ...product(id, brand, name, price, badge, swatches),
  hover: `${A}/products/${id}-${hasSide ? 'b' : 'a'}.jpg`,
});

export const SIZE_DEMO: SizeDemo = {
  name: 'Slyd',
  header: {
    logo: '/slyd-demo/icon.png',
    logoAlt: 'Slyd',
    promo: [
      { text: 'All I Want For Christmas Is ... ?', link: SHOP },
      { text: 'Extended Returns - Until 22nd Jan 27', link: '/policies/shipping-returns' },
      { text: '10% off* App! Code: APP10 *T&Cs Apply', link: null },
      { text: 'Klarna Available', link: NEW },
      { text: 'Free UK Standard Delivery On Orders £80', link: NEW },
    ],
    region: 'United Kingdom',
    nav: [
      { label: 'New In', href: NEW },
      { label: 'Gifts', href: SHOP },
      { label: "Men's", href: SHOP },
      { label: "Women's", href: SHOP },
      { label: 'Accessories', href: SHOP },
      { label: 'Brands', href: SHOP },
      { label: 'Collections', href: SHOP },
      { label: 'Sale', href: SHOP },
    ],
    searchPlaceholder: 'Search products and brands...',
  },

  home: [
    {
      kind: 'hero_image',
      picture: { src: `${A}/hero-adidas.jpg`, mobile: `${A}/hero-adidas-mobile.jpg`, alt: 'Slyd' },
      href: SHOP,
      cta: 'Shop Now',
    },
    {
      kind: 'image_banner',
      picture: { src: `${A}/banner-gifts.jpg`, mobile: `${A}/banner-gifts-mobile.jpg`, alt: 'All I want for Christmas is ... ?' },
      href: SHOP,
    },
    {
      kind: 'cards',
      title: 'Gift guide',
      cards: [
        ['card-him.jpg', 'Gifts for him'],
        ['card-her.jpg', 'Gifts for her'],
        ['card-men-fw.jpg', "Men's footwear"],
        ['card-women-fw.jpg', "Women's footwear"],
        ['card-clothing.jpg', 'Clothing'],
        ['card-accessory.jpg', 'Accessories'],
        ['card-under-20.jpg', 'Gifts under £20'],
        ['card-under-50.jpg', 'Gifts under £50'],
        ['card-under-100.jpg', 'Gifts under £100'],
        ['card-over-100.jpg', 'Gifts over £100'],
      ].map(([file, alt]) => ({ image: `${A}/${file}`, href: SHOP, alt })),
    },
    {
      kind: 'products',
      title: 'Launches',
      products: [
        product('810985', "adidas", "adidas Originals x Slyd x Billy's 'Japan City Series' Kumamoto", '£95.00', 'New In', ['products/810985-a.jpg', 'swatches/812467.jpg']),
        product('812468', "adidas", "adidas Originals x Slyd x Billy's 'Japan City Series' Kumamoto Women's", '£95.00', 'New In', []),
        product('812467', "adidas", "adidas Originals x Slyd x Billy's 'Japan City Series' Kumamoto", '£95.00', 'New In', ['products/812467-a.jpg', 'swatches/810985.jpg']),
        product('807371', "New Balance", "New Balance 1890A Women's", '£160.00', 'New In', ['products/807371-a.jpg', 'swatches/798902.jpg', 'swatches/807370.jpg']),
        product('807358', "New Balance", "New Balance 1890A", '£160.00', 'New In', ['products/807358-a.jpg', 'swatches/798889.jpg', 'swatches/798890.jpg', 'swatches/798891.jpg']),
        product('809081', "Jordan", "Jordan Air 10", '£190.00', 'New In', []),
        product('813594', "adidas", "adidas Originals ZX 8000 Made in Germany", '£170.00', 'New In', ['products/813594-a.jpg', 'swatches/806059.jpg']),
        product('828874', "Nike", "Nike Air Force 1 '01", '£135.00', 'New In', ['products/828874-a.jpg', 'swatches/799965.jpg', 'swatches/808979.jpg', 'swatches/808983.jpg']),
        product('828875', "Nike", "Nike Goadome Low Foam", '£185.00', 'New In', ['products/828875-a.jpg', 'swatches/828876.jpg']),
        product('807188', "New Balance", "New Balance 1890T", '£150.00', 'New In', ['products/807188-a.jpg', 'swatches/807189.jpg', 'swatches/807187.jpg']),
        product('807187', "New Balance", "New Balance 1890T", '£150.00', 'New In', ['products/807187-a.jpg', 'swatches/807189.jpg', 'swatches/807188.jpg']),
        product('808982', "Nike", "Nike Air Bakin High SP", '£145.00', 'New In', ['products/808982-a.jpg', 'swatches/815278.jpg', 'swatches/808981.jpg']),
        product('811766', "Keen", "Keen Jasper Ruffle Women's", '£130.00', 'New In', ['products/811766-a.jpg', 'swatches/811767.jpg']),
        product('811767', "Keen", "Keen Jasper Ruffle Women's", '£130.00', 'New In', ['products/811767-a.jpg', 'swatches/811766.jpg']),
        product('807189', "New Balance", "New Balance 1890T", '£150.00', 'New In', ['products/807189-a.jpg', 'swatches/807187.jpg', 'swatches/807188.jpg']),
        product('808981', "Nike", "Nike Air Bakin High SP", '£145.00', 'New In', ['products/808981-a.jpg', 'swatches/815278.jpg', 'swatches/808982.jpg']),
      ],
    },
    {
      kind: 'products',
      title: 'Clothing',
      products: [
        clothing('807383', "Home Grown", "Home Grown Rover Jacket", '£90.00', 'New In', ['products/807383-a.jpg', 'swatches/807384.jpg']),
        clothing('670240', "Carhartt WIP", "Carhartt WIP Landon Pant", '£95.00', null, ['products/670240-a.jpg', 'swatches/670239.jpg', 'swatches/803147.jpg', 'swatches/803148.jpg']),
        clothing('811808', "Home Grown", "Home Grown Rockwell Open Hem Joggers", '£75.00', null, ['products/811808-a.jpg', 'swatches/766495.jpg', 'swatches/772670.jpg'], false),
        clothing('821002', "Home Grown", "Home Grown x New Era New York Yankees Jacket", '£150.00', 'New In', []),
        clothing('813113', "Home Grown", "Home Grown Sway Fade Stripe Sweatshirt", '£75.00', null, []),
        clothing('803190', "Carhartt WIP", "Carhartt WIP Orman Bomber", '£280.00', null, []),
        clothing('796998', "adidas", "adidas Originals CS Camo Jacket", '£170.00', null, ['products/796998-a.jpg', 'swatches/796932.jpg']),
        clothing('821003', "Home Grown", "Home Grown x New Era New York Yankees Marker Jacket", '£105.00', 'New In', ['products/821003-a.jpg', 'swatches/813540.jpg']),
        clothing('821000', "Home Grown", "Home Grown x New Era Los Angeles Dodgers Knit Hoodie", '£95.00', 'New In', []),
        clothing('812657', "Carhartt WIP", "Carhartt WIP Dutty Studded Hoodie", '£130.00', 'New In', []),
        clothing('731345', "Home Grown", "Home Grown Cronos Jacket", '£150.00', 'Exclusive', ['products/731345-a.jpg', 'swatches/731344.jpg'], false),
        clothing('803338', "Alte Systems", "Alte Systems Axis Zip Hoodie", '£95.00', 'Exclusive', [], false),
        clothing('811820', "Home Grown", "Home Grown Rhinestone Wade Zip Hoodie", '£80.00', 'Exclusive', [], false),
        clothing('803150', "Carhartt WIP", "Carhartt WIP OG Active Jacket", '£235.00', null, [], false),
        clothing('803139', "Carhartt WIP", "Carhartt WIP Longsleeve Waffle Rugby Shirt", '£85.00', null, ['products/803139-a.jpg', 'swatches/803138.jpg']),
        clothing('803142', "Carhartt WIP", "Carhartt WIP Chinsel Script T-Shirt", '£40.00', null, ['products/803142-a.jpg', 'swatches/803141.jpg']),
      ],
    },
    {
      kind: 'image_banner',
      picture: { src: `${A}/banner-delivery.jpg`, mobile: `${A}/banner-delivery-mobile.jpg`, alt: 'Xmas delivery cut off times UK' },
      href: NEW,
    },
    {
      kind: 'banner_grid',
      columns: 3,
      items: [
        { picture: { src: `${A}/grid-keen.jpg`, mobile: null, alt: 'KEEN' }, title: 'KEEN', href: SHOP, cta: 'Shop Now' },
        { picture: { src: `${A}/grid-winter.png`, mobile: null, alt: 'Winter Jackets' }, title: 'Winter Jackets', href: SHOP, cta: 'Shop Now' },
        { picture: { src: `${A}/grid-nike.jpg`, mobile: null, alt: 'Nike' }, title: 'Nike', href: SHOP, cta: 'Shop Now' },
      ],
    },
    {
      kind: 'image_banner',
      picture: { src: `${A}/banner-returns.jpg`, mobile: `${A}/banner-returns-mobile.jpg`, alt: 'Extended returns until 22nd January 2027' },
      href: null,
    },
    {
      kind: 'banner_grid',
      columns: 2,
      items: [
        { picture: { src: `${A}/grid-salomon.png`, mobile: `${A}/grid-salomon-mobile.png`, alt: 'Salomon' }, title: 'Salomon', href: SHOP, cta: 'Shop Now' },
        { picture: { src: `${A}/grid-nb.jpg`, mobile: `${A}/grid-nb-mobile.jpg`, alt: 'New Balance 1890' }, title: 'New Balance 1890', href: SHOP, cta: 'Shop Now' },
      ],
    },
    {
      kind: 'hero_image',
      picture: { src: `${A}/hero-jordan.jpg`, mobile: `${A}/hero-jordan-mobile.jpg`, alt: "Jordan Air 4 Retro OG 'Bred'" },
      href: SHOP,
      cta: 'Shop Now',
    },
    {
      kind: 'app_band',
      title: 'Download our app',
      badges: [
        { src: `${A}/app-store.svg`, alt: 'Download on the App Store', href: '/about' },
        { src: `${A}/google-play.svg`, alt: 'Get it on Google Play', href: '/about' },
      ],
    },
  ],

  footer: {
    columns: [
      {
        title: 'Help',
        links: [
          { label: 'Help Hub', href: '/contact' },
          { label: 'Delivery', href: '/policies/shipping-returns' },
          { label: 'Returns', href: '/policies/shipping-returns' },
          { label: 'FAQs', href: '/faq' },
          { label: 'Stores', href: '/contact' },
          { label: 'Track my order', href: '/track-order' },
          { label: 'Contact Us', href: '/contact' },
        ],
      },
      {
        title: 'More',
        links: [
          { label: 'About Us', href: '/about' },
          { label: 'Our App', href: '/about' },
          { label: 'Our Blog', href: '/about' },
          { label: 'Student Discount', href: '/about' },
          { label: 'Emergency Services Discount', href: '/about' },
          { label: 'Klarna', href: '/about' },
          { label: 'Become an affiliate', href: '/about' },
          { label: 'Black Friday', href: SHOP },
        ],
      },
      {
        title: 'Policies',
        links: [
          { label: 'Cookie Policy', href: '/policies/privacy' },
          { label: 'Cookie Settings', href: '/policies/privacy' },
          { label: 'Privacy Policy', href: '/policies/privacy' },
          { label: 'Terms & Conditions', href: '/policies/terms' },
          { label: 'Accessibility', href: '/about' },
          { label: 'Site Security', href: '/policies/terms' },
          { label: 'Modern Slavery Statement', href: '/about' },
          { label: 'Waste Electrical Or Electronic Equipment', href: '/about' },
          { label: 'Corporate', href: '/about' },
          { label: 'Careers', href: '/about' },
        ],
      },
    ],
    pitchLead: 'Sign up to get ',
    pitchStrong: '10% off*',
    copy: 'Sign up to our newsletter for exclusive offers, events and news from Slyd. You can unsubscribe at any time, read our ',
    privacyLabel: 'privacy policy',
    emailPlaceholder: 'Enter your email address',
    rating: null,
    socials: [
      { network: 'facebook', label: 'Facebook' },
      { network: 'instagram', label: 'Instagram' },
      { network: 'tiktok', label: 'TikTok' },
      { network: 'youtube', label: 'YouTube' },
    ],
    copyright: 'Copyright ©2026 Slyd. All rights reserved.',
    region: 'United Kingdom',
    payments: [
      ['pay-visa.svg', 'Visa'],
      ['pay-mastercard.svg', 'Mastercard'],
      ['pay-apple.svg', 'Apple Pay'],
      ['pay-gpay.svg', 'Google Pay'],
      ['pay-paypal.svg', 'PayPal'],
      ['pay-klarna.svg', 'Klarna'],
      ['pay-clearpay.svg', 'Clearpay'],
      ['pay-shoppay.svg', 'Shop Pay'],
    ].map(([file, alt]) => ({ src: `${A}/${file}`, alt })),
  },
};

/**
 * The Classic (size-style) home, header and footer for this store.
 *
 * - The demo store: always SIZE_DEMO (Slyd), in development and live. It is
 *   the reference template: do not change it.
 * - Every other store: the Slyd starter with the store's own name, logo,
 *   categories and products, plus that store's own refinements, if any, from
 *   src/clients/. One client's changes never show on another's store.
 * - No store (unknown host): nothing.
 */
export function sizeDemo(store?: { slug: string; subdomain?: string | null; name: string } | null): SizeDemo | null {
  if (!store) return null;
  // The demo store's template is fixed: never change what it shows.
  if (store.slug === DEMO_STORE_SLUG) return SIZE_DEMO;
  return storeTemplate(store);
}

