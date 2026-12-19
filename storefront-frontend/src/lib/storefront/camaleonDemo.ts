/**
 * Camaleon Payyans (camaleonpayyans): Basic plan client, Classic template.
 * Men's and kids' fashion in Konni, Pathanamthitta, since 2013. Details from
 * their Tally onboarding form (2026-12-12).
 *
 * The violet look (Pantone 267 C, white, dark violet; see VIOLET_LOOK).
 * The logo is theirs (public/camaleon/: logo-original.jpg as sent, logo.png
 * transparent, logo-header-violet.png for the white header, logo-header.png
 * white-lettered for the footer). The pictures are the Slyd demo's, as
 * placeholders until their photos arrive. Product rails show their real
 * catalogue and stay hidden while it is empty.
 */
import type { SizeDemo } from './sizeDemo';

export const CAMALEON_STORE_SLUG = 'camaleonpayyans';

const C = '/camaleon';
const P = '/slyd-demo'; // placeholder pictures
const SHOP = '/products';
const NEW = '/products?sort=newest';
const SHIPPING = '/policies/shipping-returns';
const col = (slug: string) => `/collections/${slug}`;

const MEN = [
  { label: 'Casual Shirts', slug: 'casual-shirts' },
  { label: 'Formal Shirts', slug: 'formal-shirts' },
  { label: 'T-Shirts', slug: 't-shirts' },
  { label: 'Trousers', slug: 'trousers' },
  { label: 'Jeans', slug: 'jeans' },
  { label: 'Hoodies', slug: 'hoodies' },
  { label: 'Jackets', slug: 'jackets' },
];
const KIDS = [
  { label: 'Kids Shirts', slug: 'kids-shirts' },
  { label: 'Kids T-Shirts', slug: 'kids-t-shirts' },
  { label: 'Kids Trousers', slug: 'kids-trousers' },
  { label: 'Kids Jeans', slug: 'kids-jeans' },
];
const ACCESSORIES = [
  { label: 'Belts', slug: 'belt' },
  { label: 'Socks', slug: 'socks' },
];

/** The brands they sell (logos cut from the collage they sent, 2026-12-12). */
const BRANDS = [
  { name: 'Cool Colors', logo: `${C}/brands/cool-colors.png`, bg: '#383f78' },
  { name: 'Minister White', logo: `${C}/brands/minister-white.png`, bg: '#020101' },
  { name: 'Peter England', logo: `${C}/brands/peter-england.png`, bg: '#026630' },
  { name: 'Clarke Gable', logo: `${C}/brands/clarke-gable.png`, bg: '#000000' },
  { name: 'Accoy', logo: `${C}/brands/accoy.png`, bg: '#fefefe' },
  { name: 'Otto', logo: `${C}/brands/otto.png`, bg: '#fefefe' },
  { name: 'Jhon Kiwis', logo: `${C}/brands/jhon-kiwis.png`, bg: '#ffffff' },
  { name: 'Blue Leaf', logo: `${C}/brands/blue-leaf.png`, bg: '#ffffff' },
  { name: 'North Republic', logo: `${C}/brands/north-republic.png`, bg: '#ffffff' },
  { name: 'Cross', logo: `${C}/brands/cross.png`, bg: '#ffffff' },
  { name: 'Cross Color', logo: `${C}/brands/cross-color.png`, bg: '#ffffff' },
  { name: 'F2', logo: `${C}/brands/f2.png`, bg: '#000000' },
  { name: 'Terror Jeans', logo: `${C}/brands/terror-jeans.png`, bg: '#2a3393' },
  { name: 'Citrus', logo: `${C}/brands/citrus.png`, bg: '#fef8f3' },
  { name: 'Killer', logo: `${C}/brands/killer.png`, bg: '#000000' },
  { name: 'Pan America', logo: `${C}/brands/pan-america.png`, bg: '#ffffff' },
  { name: '35', logo: `${C}/brands/brand-35.png`, bg: '#ffffff' },
];

const links = (items: { label: string; slug: string }[]) => items.map(i => ({ label: i.label, href: col(i.slug) }));

export const CAMALEON_DEMO: SizeDemo = {
  name: 'Camaleon Payyans',
  look: 'violet',
  header: {
    logo: `${C}/logo-header-violet.png`,
    logoAlt: 'Camaleon Payyans',
    promo: [
      { text: 'Style For Every Generation: Men & Kids Fashion Since 2013', link: NEW },
      { text: 'Delivery Across Kerala For Just ₹100', link: SHIPPING },
      { text: 'Secure Online Payment: UPI And Cards', link: SHIPPING },
    ],
    region: '',
    locale: 'India · ₹ INR',
    nav: [
      { label: 'New In', href: NEW },
      { label: "Men's", href: col('casual-shirts'), children: links(MEN) },
      { label: 'Kids', href: col('kids-shirts'), children: links(KIDS) },
      { label: 'Accessories', href: col('belt'), children: links(ACCESSORIES) },
      { label: 'Winter Wear', href: col('jackets'), children: links(MEN.filter(m => m.slug === 'hoodies' || m.slug === 'jackets')) },
      { label: 'Brands', href: '/#brands' },
      { label: 'Shop All', href: SHOP },
    ],
    searchPlaceholder: 'Search shirts, jeans, kids wear...',
  },

  home: [
    {
      kind: 'hero_slides',
      slides: [
        {
          picture: { src: `${P}/hero-1-poster.jpg`, mobile: null, alt: 'New season at Camaleon Payyans' },
          heading: 'Style for every generation',
          text: "The latest trends in men's and kids' fashion, from Konni since 2013.",
          href: NEW,
          cta: 'Shop Now',
        },
        {
          picture: { src: `${P}/hero-2-poster.jpg`, mobile: null, alt: 'Shirts' },
          heading: 'The shirt edit',
          text: 'Casual and formal shirts for every day and every occasion.',
          href: col('casual-shirts'),
          cta: 'Shop Shirts',
        },
        {
          picture: { src: `${P}/hero-3-poster.jpg`, mobile: null, alt: 'Kids wear' },
          heading: 'Kids wear',
          text: 'Shirts, T-shirts, jeans and trousers for the little ones.',
          href: col('kids-shirts'),
          cta: 'Shop Kids',
        },
      ],
    },
    { kind: 'store_products', title: 'New In', source: 'newest', href: NEW },
    {
      kind: 'cards',
      title: 'Shop by category',
      cards: [
        { image: `${P}/shirt-1-a.jpg`, href: col('casual-shirts'), alt: 'Casual Shirts' },
        { image: `${P}/shirt-2-a.jpg`, href: col('formal-shirts'), alt: 'Formal Shirts' },
        { image: `${P}/top-1-a.jpg`, href: col('t-shirts'), alt: 'T-Shirts' },
        { image: `${P}/shirt-1-b.jpg`, href: col('jeans'), alt: 'Jeans' },
        { image: `${P}/shirt-2-b.jpg`, href: col('trousers'), alt: 'Trousers' },
        { image: `${P}/top-1-b.jpg`, href: col('kids-shirts'), alt: 'Kids' },
        { image: `${P}/shirt-1-c.jpg`, href: col('hoodies'), alt: 'Hoodies' },
        { image: `${P}/shirt-2-c.jpg`, href: col('jackets'), alt: 'Jackets' },
      ],
    },
    { kind: 'store_products', title: 'Best Sellers', source: 'featured', href: SHOP },
    {
      kind: 'tiles',
      title: 'Shop the range',
      items: [
        { picture: { src: `${P}/shirt-1-a.jpg`, mobile: null, alt: 'Shirts' }, title: 'Shirts', href: col('casual-shirts'), cta: 'Shop Now' },
        { picture: { src: `${P}/shirt-2-b.jpg`, mobile: null, alt: 'Jeans' }, title: 'Jeans', href: col('jeans'), cta: 'Shop Now' },
        { picture: { src: `${P}/top-1-c.jpg`, mobile: null, alt: 'Kids wear' }, title: 'Kids Wear', href: col('kids-shirts'), cta: 'Shop Now' },
        { picture: { src: `${P}/shirt-2-a.jpg`, mobile: null, alt: 'Winter jackets' }, title: 'Winter Jackets', href: col('jackets'), cta: 'Shop Now' },
        { picture: { src: `${P}/top-1-a.jpg`, mobile: null, alt: 'T-shirts' }, title: 'T-Shirts', href: col('t-shirts'), cta: 'Shop Now' },
      ],
    },
    {
      kind: 'brands',
      title: 'Brands we stock',
      text: 'Shirts, trousers and jeans from the labels you trust.',
      brands: BRANDS,
    },
    {
      kind: 'campaign',
      eyebrow: 'Winter edit',
      title: 'Hoodies & jackets are in',
      text: 'Layer up for the season with our new hoodies and jackets, delivered anywhere in Kerala for ₹100.',
      picture: { src: `${P}/hero-2-poster.jpg`, mobile: null, alt: 'Hoodies and jackets' },
      href: col('jackets'),
      cta: 'Shop Now',
    },
    {
      kind: 'banner_grid',
      columns: 3,
      items: [
        { picture: { src: `${P}/shirt-1-a.jpg`, mobile: null, alt: 'Men' }, title: 'Men', href: col('casual-shirts'), cta: 'Shop Now' },
        { picture: { src: `${P}/top-1-c.jpg`, mobile: null, alt: 'Kids' }, title: 'Kids', href: col('kids-shirts'), cta: 'Shop Now' },
        { picture: { src: `${P}/shirt-2-a.jpg`, mobile: null, alt: 'Accessories' }, title: 'Belts & Socks', href: col('belt'), cta: 'Shop Now' },
      ],
    },
    {
      kind: 'text_banner',
      tone: 'dark',
      eyebrow: 'Visit our shop',
      title: 'YMCA Building, Konni',
      text: 'Near the private bus stand, Konni, Pathanamthitta, Kerala. Questions? WhatsApp us on +91 94461 13511.',
      href: '/contact',
      cta: 'Contact us',
    },
  ],

  footer: {
    about: {
      logo: `${C}/logo-header.png`,
      alt: 'Camaleon Payyans',
      text: "Men's and kids' fashion from Konni since 2013, where quality, style and trust come together.",
    },
    columns: [
      {
        title: 'Help',
        links: [
          { label: 'Contact Us', href: '/contact' },
          { label: 'Delivery', href: SHIPPING },
          { label: 'Track My Order', href: '/track-order' },
          { label: 'FAQs', href: '/faq' },
        ],
      },
      {
        title: 'Shop',
        links: [
          { label: 'New In', href: NEW },
          { label: "Men's", href: col('casual-shirts') },
          { label: 'Kids', href: col('kids-shirts') },
          { label: 'Accessories', href: col('belt') },
          { label: 'Shop All', href: SHOP },
        ],
      },
      {
        title: 'Company',
        links: [
          { label: 'About Us', href: '/about' },
          { label: 'Privacy Policy', href: '/policies/privacy' },
          { label: 'Terms & Conditions', href: '/policies/terms' },
          { label: 'Shipping Policy', href: SHIPPING },
        ],
      },
    ],
    pitchLead: 'Sign up for ',
    pitchStrong: 'new arrivals',
    copy: 'New arrivals and offers from Camaleon Payyans. Unsubscribe at any time, read our ',
    privacyLabel: 'privacy policy',
    emailPlaceholder: 'Your email address',
    rating: null,
    socials: [
      { network: 'instagram', label: 'Instagram' },
      { network: 'facebook', label: 'Facebook' },
    ],
    copyright: '© 2026 Camaleon Payyans, Konni. All rights reserved.',
    region: '',
    payments: [],
    paymentLabels: ['UPI', 'VISA', 'Mastercard', 'RuPay', 'Net Banking'],
  },
};
