/**
 * The size.co.uk homepage as content (captured 2026-12-09), for previewing the
 * Classic template exactly as the original looks.
 *
 *   node scripts/download-size-demo.mjs        # once: images into public/size-demo/
 *
 * The local reference preview is enabled automatically in development.
 *
 * Local only: ignored in production builds, and public/size-demo/ is
 * gitignored (size?'s own pictures). Links point at this store's own pages.
 * Replace this content with the store's own when customising the template.
 */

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
  | { kind: 'app_band'; title: string; badges: { src: string; alt: string; href: string }[] };

export interface ClassicHeaderDemo {
  logo: string;
  logoAlt: string;
  promo: { text: string; link: string | null }[];
  region: string;
  nav: DemoLink[];
  searchPlaceholder: string;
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
}

export interface SizeDemo {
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
  badge: string | null = 'New In',
): DemoProduct => ({
  id,
  href: SHOP,
  brand,
  name,
  price,
  image: `${A}/products/${id}-a.jpg`,
  hover: `${A}/products/${id}-b.jpg`,
  badge,
});

export const SIZE_DEMO: SizeDemo = {
  header: {
    logo: '/images/slyd-icon.png',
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
      kind: 'hero_video',
      video: `${A}/hero-1.mp4`,
      poster: `${A}/hero-1-poster.jpg`,
      mobile: `${A}/hero-1-mobile.jpg`,
      href: SHOP,
      cta: 'Shop Now',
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
      kind: 'image_banner',
      picture: { src: `${A}/banner-keen.jpg`, mobile: `${A}/banner-keen-mobile.jpg`, alt: 'Keen' },
      href: SHOP,
    },
    {
      kind: 'products',
      title: 'Top Picks',
      products: [
        product('809081', 'Jordan', 'Jordan Air 10', '£190.00'),
        product('813594', 'adidas', 'adidas Originals ZX 8000 Made in Germany', '£170.00'),
        product('828874', 'Nike', "Nike Air Force 1 '01", '£135.00'),
        product('828875', 'Nike', 'Nike Goadome Low Foam', '£185.00'),
        product('807188', 'New Balance', 'New Balance 1890T', '£150.00'),
        product('807187', 'New Balance', 'New Balance 1890T', '£150.00'),
        product('808982', 'Nike', 'Nike Air Bakin High SP', '£145.00'),
        product('811766', 'Keen', "Keen Jasper Ruffle Women's", '£130.00'),
        product('811767', 'Keen', "Keen Jasper Ruffle Women's", '£130.00'),
        product('807189', 'New Balance', 'New Balance 1890T', '£150.00'),
        product('808981', 'Nike', 'Nike Air Bakin High SP', '£145.00'),
        product('813576', 'adidas', 'adidas Originals Samba Bowling', '£140.00'),
        product('813617', 'adidas', "adidas Originals BW Army Women's", '£130.00'),
        product('710699', 'adidas', 'adidas Originals Stan Smith Freizeit', '£130.00'),
        product('838743', 'Nike', "Nike Air Max 95 Big Bubble Women's", '£175.00'),
        product('838742', 'Nike', 'Nike Air Max 95 Big Bubble', '£175.00', null),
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
        { picture: { src: `${A}/grid-nike.jpg`, mobile: null, alt: 'Nike' }, title: 'Nike', href: SHOP, cta: 'Shop Now' },
        { picture: { src: `${A}/grid-winter.jpg`, mobile: null, alt: 'Winter Essentials' }, title: 'Winter Essentials', href: SHOP, cta: 'Shop Now' },
        { picture: { src: `${A}/grid-jordan.png`, mobile: null, alt: "Jordan Air 4 Retro 'Bred'" }, title: "Jordan Air 4 Retro 'Bred'", href: SHOP, cta: 'Shop Now' },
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
        { picture: { src: `${A}/grid-nb.jpg`, mobile: `${A}/grid-nb-mobile.jpg`, alt: 'New Balance 1890' }, title: 'New Balance 1890', href: SHOP, cta: 'Shop Now' },
        { picture: { src: `${A}/grid-danner.png`, mobile: `${A}/grid-danner-mobile.png`, alt: 'Introducing Danner' }, title: 'Introducing Danner', href: SHOP, cta: 'Shop Now' },
      ],
    },
    {
      kind: 'hero_image',
      picture: { src: `${A}/banner-fred-perry.jpg`, mobile: `${A}/banner-fred-perry-mobile.jpg`, alt: 'Fred Perry, a size? exclusive' },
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
    rating: { score: '4.2', reviews: '37,925 reviews' },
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
 * The size-style demo content for this store: the live demo store (slug
 * "demo") gets Slyd with our own pictures, everywhere and in production; other
 * stores get the size.co.uk reference in development only.
 */
export function sizeDemo(storeSlug?: string | null): SizeDemo | null {
  if (storeSlug === DEMO_STORE_SLUG) return SLYD_DEMO;
  if (process.env.NODE_ENV === 'production') return null;
  return SIZE_DEMO;
}
