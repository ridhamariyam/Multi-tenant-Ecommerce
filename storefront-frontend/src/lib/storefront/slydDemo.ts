/**
 * The live demo store (demo.ecommee.online): Slyd, laid out exactly like the
 * size.co.uk reference (see sizeDemo.ts) but with our own photos, videos and
 * products only. The files in public/slyd-demo/ are copies of
 * backend/app/commands/demo_media, and the product links match the slugs
 * `python -m app.commands.demo_boutique` seeds.
 */
import type { DemoProduct, SizeDemo } from './sizeDemo';

export const DEMO_STORE_SLUG = 'demo';

const A = '/slyd-demo';
const SHOP = '/products';
const NEW = '/products?sort=newest';
const SHIRTS = '/collections/shirts';
const TOPS = '/collections/tops';
const DRESSES = '/collections/dresses';

const product = (slug: string, name: string, price: string, image: string, hover: string, badge: string | null = 'New In'): DemoProduct => ({
  id: slug,
  href: `/products/${slug}`,
  brand: 'Slyd',
  name,
  price,
  image: `${A}/${image}`,
  hover: `${A}/${hover}`,
  badge,
});

/** Slyd's navy-and-white palette (the same as the local size.co.uk reference). */
const NAVY = '#0a1f44';

export const SLYD_DEMO: SizeDemo = {
  name: 'Slyd',
  accent: { bg: '#ffffff', ink: NAVY, band: NAVY, dark: NAVY, whiteLogo: true },
  header: {
    logo: `${A}/icon.png`,
    logoAlt: 'Slyd',
    promo: [
      { text: 'New Season: Checks And Stripes', link: NEW },
      { text: 'Free Delivery On Orders Over ₹1,499', link: '/policies/shipping-returns' },
      { text: 'Cash On Delivery Available', link: '/policies/shipping-returns' },
      { text: 'Easy Exchanges Within 7 Days', link: '/policies/shipping-returns' },
    ],
    region: '',
    nav: [
      { label: 'New In', href: NEW },
      { label: 'Shirts', href: SHIRTS },
      { label: 'Tops', href: TOPS },
      { label: 'Dresses', href: DRESSES },
      { label: 'Shop All', href: SHOP },
    ],
    searchPlaceholder: 'Search products...',
  },

  home: [
    {
      kind: 'hero_video',
      video: `${A}/hero-1.mp4`,
      poster: `${A}/hero-1-poster.jpg`,
      mobile: `${A}/hero-1-poster.jpg`,
      href: SHOP,
      cta: 'Shop Now',
    },
    {
      kind: 'cards',
      title: 'Shop by category',
      cards: [
        { image: `${A}/shirt-1-a.jpg`, href: SHIRTS, alt: 'Shirts' },
        { image: `${A}/top-1-a.jpg`, href: TOPS, alt: 'Tops' },
        { image: `${A}/dress-1-a.jpg`, href: DRESSES, alt: 'Dresses' },
        { image: `${A}/shirt-2-b.jpg`, href: NEW, alt: 'New in' },
        { image: `${A}/shirt-1-c.jpg`, href: SHIRTS, alt: 'Stripes' },
        { image: `${A}/top-1-c.jpg`, href: TOPS, alt: 'Checks' },
        { image: `${A}/shirt-2-c.jpg`, href: SHOP, alt: 'Under ₹2,500' },
        { image: `${A}/dress-1-b.jpg`, href: SHOP, alt: 'Shop all' },
      ],
    },
    {
      kind: 'image_banner',
      picture: { src: `${A}/hero-2-poster.jpg`, mobile: null, alt: 'The shirt edit' },
      href: SHIRTS,
    },
    {
      kind: 'products',
      title: 'Top Picks',
      products: [
        product('olive-check-shirt-dress', 'Olive Check Shirt Dress', '₹2,890.00', 'dress-1-a.jpg', 'dress-1-b.jpg'),
        product('moss-stripe-oversized-shirt', 'Moss Stripe Oversized Shirt', '₹1,990.00', 'shirt-1-b.jpg', 'shirt-1-a.jpg'),
        product('cocoa-stripe-loop-shirt', 'Cocoa Stripe Loop-Button Shirt', '₹2,190.00', 'shirt-2-b.jpg', 'shirt-2-a.jpg'),
        product('lemon-stripe-loop-shirt', 'Lemon Stripe Loop-Button Shirt', '₹2,190.00', 'shirt-2-c.jpg', 'shirt-2-a.jpg'),
        product('madder-check-smock-top', 'Madder Check Smock Top', '₹1,690.00', 'top-1-a.jpg', 'top-1-b.jpg', null),
      ],
    },
    {
      kind: 'text_banner',
      tone: 'dark',
      eyebrow: 'Delivery across India',
      title: 'Free delivery over ₹1,499',
      text: 'Dispatched within 2 working days, at your door in 3 to 7. Below ₹1,499 delivery is just ₹100.',
      href: '/policies/shipping-returns',
      cta: 'Delivery info',
    },
    {
      kind: 'hero_video',
      video: `${A}/hero-2.mp4`,
      poster: `${A}/hero-2-poster.jpg`,
      mobile: `${A}/hero-2-poster.jpg`,
      href: SHIRTS,
      cta: 'Shop Shirts',
    },
    {
      kind: 'banner_grid',
      columns: 3,
      items: [
        { picture: { src: `${A}/shirt-1-a.jpg`, mobile: null, alt: 'Shirts' }, title: 'Shirts', href: SHIRTS, cta: 'Shop Now' },
        { picture: { src: `${A}/top-1-b.jpg`, mobile: null, alt: 'Tops' }, title: 'Tops', href: TOPS, cta: 'Shop Now' },
        { picture: { src: `${A}/dress-1-a.jpg`, mobile: null, alt: 'Dresses' }, title: 'Dresses', href: DRESSES, cta: 'Shop Now' },
      ],
    },
    {
      kind: 'text_banner',
      tone: 'light',
      eyebrow: 'Wrong size? No problem',
      title: 'Easy 7-day exchanges',
      text: 'Swap any unworn piece with its tags on for another size or colour within 7 days of delivery.',
      href: null,
      cta: null,
    },
    {
      kind: 'banner_grid',
      columns: 2,
      items: [
        { picture: { src: `${A}/shirt-2-a.jpg`, mobile: null, alt: 'The loop-button shirt' }, title: 'The Loop-Button Shirt', href: SHIRTS, cta: 'Shop Now' },
        { picture: { src: `${A}/top-1-c.jpg`, mobile: null, alt: 'Madder check' }, title: 'Madder Check', href: TOPS, cta: 'Shop Now' },
      ],
    },
    {
      kind: 'hero_video',
      video: `${A}/hero-3.mp4`,
      poster: `${A}/hero-3-poster.jpg`,
      mobile: `${A}/hero-3-poster.jpg`,
      href: TOPS,
      cta: 'Shop Tops',
    },
    {
      kind: 'text_banner',
      tone: 'light',
      eyebrow: 'Pay when it arrives',
      title: 'Cash on delivery',
      text: 'Pay in cash or by UPI to the courier when your order reaches you. No card needed.',
      href: SHOP,
      cta: 'Shop Now',
    },
  ],

  footer: {
    columns: [
      {
        title: 'Help',
        links: [
          { label: 'Contact Us', href: '/contact' },
          { label: 'Delivery', href: '/policies/shipping-returns' },
          { label: 'Exchanges', href: '/policies/shipping-returns' },
          { label: 'FAQs', href: '/faq' },
          { label: 'Track my order', href: '/track-order' },
        ],
      },
      {
        title: 'Shop',
        links: [
          { label: 'New In', href: NEW },
          { label: 'Shirts', href: SHIRTS },
          { label: 'Tops', href: TOPS },
          { label: 'Dresses', href: DRESSES },
          { label: 'About Us', href: '/about' },
        ],
      },
      {
        title: 'Policies',
        links: [
          { label: 'Privacy Policy', href: '/policies/privacy' },
          { label: 'Terms & Conditions', href: '/policies/terms' },
          { label: 'Shipping & Exchanges', href: '/policies/shipping-returns' },
        ],
      },
    ],
    pitchLead: 'Sign up for ',
    pitchStrong: 'new drops',
    copy: 'Sign up to our newsletter for new arrivals and offers from Slyd. You can unsubscribe at any time, read our ',
    privacyLabel: 'privacy policy',
    emailPlaceholder: 'Enter your email address',
    rating: null,
    socials: [
      { network: 'instagram', label: 'Instagram' },
      { network: 'facebook', label: 'Facebook' },
      { network: 'youtube', label: 'YouTube' },
    ],
    copyright: 'Copyright ©2026 Slyd. All rights reserved.',
    region: '',
    payments: [],
  },
};
