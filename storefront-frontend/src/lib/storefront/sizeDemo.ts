import { CAMALEON_DEMO, CAMALEON_STORE_SLUG } from './camaleonDemo';
import { DEMO_STORE_SLUG, SLYD_DEMO } from './slydDemo';


const A = '/size-demo';

export interface DemoLink {
  label: string;
  href: string;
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
  | { kind: 'hero_image'; picture: DemoPicture; href: string; cta: string }
  | { kind: 'cards'; title: string; cards: { image: string; href: string; alt: string }[] }
  | { kind: 'image_banner'; picture: DemoPicture; href: string | null }
  | { kind: 'text_banner'; tone: 'dark' | 'light'; eyebrow: string; title: string; text: string; href: string | null; cta: string | null }
  | { kind: 'products'; title: string; products: DemoProduct[] }
  | { kind: 'banner_grid'; columns: 2 | 3; items: { picture: DemoPicture; title: string; href: string; cta: string }[] }
  | { kind: 'app_band'; title: string; badges: { src: string; alt: string; href: string }[] }
  /** Hero carousel with a heading, text and button on each slide (violet look). */
  | { kind: 'hero_slides'; slides: { picture: DemoPicture; heading: string; text: string; href: string; cta: string }[] }
  /** The store's own products from its catalogue (hidden while it has none). */
  | { kind: 'store_products'; title: string; source: 'newest' | 'featured'; href: string }
  /** A row of five equal promo tiles: picture, title, small button. */
  | { kind: 'tiles'; title: string; items: { picture: DemoPicture; title: string; href: string; cta: string }[] }
  /** A wall of the brands the store sells: logo cards, each a search for that brand. */
  | { kind: 'brands'; title: string; text: string; brands: { name: string; logo: string; bg: string }[] }
  /** A wide campaign banner: text left on the dark colour, picture right. */
  | { kind: 'campaign'; eyebrow: string; title: string; text: string; picture: DemoPicture; href: string; cta: string };

/** A main-menu link; children open as a dropdown, highlight colours it (e.g. Sale). */
export interface DemoNavLink extends DemoLink {
  children?: DemoLink[];
  highlight?: boolean;
}

/**
 * The violet look (Pantone 267 C, white and dark violet): white header,
 * dark-violet menu and footer, violet buttons and badges. Only stores whose
 * demo content asks for it get it; everything is scoped under
 * [data-classic-look='violet'].
 */
export const VIOLET_LOOK = {
  primary: '#5F259F',
  dark: '#30134D',
  accent: '#9333CC',
  background: '#FFFFFF',
  card: '#F5F5F7',
  ink: '#18121F',
  muted: '#6B6572',
  line: '#E8E4EC',
  hover: '#4B1B80',
} as const;

export interface ClassicHeaderDemo {
  logo: string;
  logoAlt: string;
  promo: { text: string; link: string | null }[];
  region: string;
  nav: DemoNavLink[];
  searchPlaceholder: string;
  /** Country and currency, shown in the header (violet look). */
  locale?: string;
}

export interface ClassicFooterDemo {
  columns: { title: string; links: DemoLink[] }[];
  pitchLead: string;
  pitchStrong: string;
  copy: string;
  privacyLabel: string;
  emailPlaceholder: string;
  /** A review-site score; leave null unless the store really has one. */
  rating: { score: string; reviews: string } | null;
  socials: { network: 'facebook' | 'instagram' | 'tiktok' | 'youtube'; label: string }[];
  copyright: string;
  region: string;
  payments: { src: string; alt: string }[];
  /** Logo and a line about the store, as the footer's first column. */
  about?: { logo: string; alt: string; text: string };
  /** Payment methods as text chips, when there are no logo files. */
  paymentLabels?: string[];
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
  /** An alternative Classic look; see VIOLET_LOOK. */
  look?: 'violet';
  header: ClassicHeaderDemo;
  home: DemoBlock[];
  footer: ClassicFooterDemo;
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
 * The size-style demo content for this store. In development every store,
 * the demo store (slug "demo") included, shows the exact size.co.uk
 * reference. In production (size?'s pictures never ship) the live demo store
 * gets Slyd with our own pictures, and other stores get nothing.
 */
export function sizeDemo(storeSlug?: string | null): SizeDemo | null {
  // Client stores with their own Classic content, in development and production.
  if (storeSlug === CAMALEON_STORE_SLUG) return CAMALEON_DEMO;
  if (process.env.NODE_ENV !== 'production') return SIZE_DEMO;
  return SIZE_DEMO
}
