/**
 * Camaleon Payyans (store slug "camaleonpayyans"): the Slyd demo's layout
 * (promo bar, menu, home blocks, footer) filled with this shop's own details,
 * from its onboarding form (Tally "Ecomme: Store Onboarding", 12 Dec 2026):
 *
 * - Men's & kids fashion since 2013, "Style for Every Generation".
 * - Shop: YMCA Building, near private bus stand, Konni, Pathanamthitta, Kerala.
 * - Customer support on WhatsApp +91 94461 13511.
 * - Instagram payyans_konni, Facebook page.
 * - Delivers across Kerala by India Post, ₹100, about 5 days.
 * - Online payment only (UPI, cards); no cash on delivery.
 * - No returns or exchanges.
 * - Colours: Pantone 267 C (violet) and white.
 *
 * Their own banners open the home (the three side by side) and fill the tiles. The demo's pictures of other brands
 * (and its UK delivery, returns, Klarna and app promises) are not used: they
 * aren't true of this shop. Product rows show the store's own products.
 *
 * Everything of this client lives in this folder. originals/ holds the files
 * the client sent; they are not imported, so they never ship.
 */
import { categorySlug } from '@/lib/catalogue/slug';

import type { ClientRefine } from '../shared/types';

// Their banners, men with boys (hero.jpg, 2172x724: three 724px panels side by side) for the wide hero;
// on phones the first panel alone (hero-mobile.jpg, cropped from hero.jpg to the earlier phone shape).
// originals/banner-*.png are their earlier men-with-women banners, no longer used.
// Their "Every Occasion" strip (originals/Every Occasion.webp): cropped, white margins off, the same on every
// device; at 2x (high-quality resize, light sharpening) so the text stays crisp on sharp screens. Cropped top and
// bottom to the "Delivered across Kerala" banner's shape (1571:218), so the two bands are the same size.
import everyOccasion from './every-occasion.webp';
import hero from './hero.jpg';
import heroMobile from './hero-mobile.jpg';
// An earlier banner of theirs (a check shirt), its phone crop on the Casual Shirts card.
import shirtsBannerMobile from './shirts-banner-mobile.jpg';
// New In: their linen trousers picture (originals/new-in.png, 558px wide) at 2x with light sharpening, for sharp screens.
import newIn from './new-in.webp';
// Hoodies & Sweatshirts: their grey half-zip sweatshirt picture (originals/hoodies.png, 560px wide) at 2x with light sharpening.
import hoodies from './hoodies.webp';
// Shop All: their shirt-in-a-Camaleon-bag picture (originals/shop-all.png, 557px wide) at 2x with light sharpening.
import shopAll from './shop-all.webp';
// Trousers (Shop by category): their jeans-on-a-chair picture (originals/bottom.jpg), cropped to the jeans and chair
// (its headline and the other brand's marks at the foot left out).
import trousersTile from './trousers.webp';
// Hoodies & Sweatshirts (Shop by category): their light blue hoodie close-up (originals/hoodie.jpg).
import hoodieCard from './hoodie-card.webp';
// Kids (Shop by category): their brown "Dino Club" kids T-shirt on a hanger (originals/kidsshirt.jpg).
import kidsCard from './kids-card.webp';
// Belts and Socks (Shop by category): their brown leather belt and green ribbed socks (originals/belt.jpg, socks.jpg).
import beltsCard from './belts-card.webp';
import socksCard from './socks-card.webp';
// Curated Branded Collections: their poster (originals/curated-collections.png) rebuilt for the white page:
// its own letters lifted out, the ones the trousers hid restored from identical letters, all in dark violet
// (cream over the trousers); the trousers from their separate picture (originals/curated-trousers.png),
// placed where the poster has them. Background removed. The repeated "NEW BRANDS. / NEW STYLES." lines taken
// out (the trousers under them restored) and the empty top trimmed; a Shop Now button sits under it instead.
import curated from './curated-collections.webp';
// The brands they stock (brands/: logos and where each came from, in brands/SOURCES.md).
import coolColorsLogo from './brands/cool-colors.webp';
import ministerWhiteLogo from './brands/minister-white.webp';
import peterEnglandLogo from './brands/peter-england.webp';
import clarkeGableLogo from './brands/clarke-gable.webp';
import accoyLogo from './brands/accoy.webp';
import ottoLogo from './brands/otto.webp';
import jhonKiwisLogo from './brands/jhon-kiwis.webp';
import blueLeafLogo from './brands/blue-leaf.webp';
import f2Logo from './brands/f2.webp';
import citrusLogo from './brands/citrus.webp';
import killerLogo from './brands/killer.webp';
import panAmericaLogo from './brands/pan-america.webp';
// Their logo (originals/logo.jpeg, white on black) made for a white header: transparent, the swirl beside the name, the name in dark violet.
import logo from './logo.png';
// The footer's mark: only the swirl from their logo (originals/logo.jpeg), no name, its black ground made transparent
// so the pink-to-violet gradient sits on the dark violet footer.
import logoIcon from './logo-icon.png';
// Two of their product photos (products/1.jpg, 2.jpg, 206px): their logo, the Onam lettering and the "Boys 2Y to 16Y"
// badge painted out, then upscaled 4x (824px) with Real-ESRGAN. They fill Launches until the store has products of its own.
import product1 from './products/1.webp';
import product2 from './products/2.webp';
import payGpay from '../shared/payments/pay-gpay.svg';
import payMastercard from '../shared/payments/pay-mastercard.svg';
import payVisa from '../shared/payments/pay-visa.svg';

const SHOP = '/products';
const NEW = '/products?sort=newest';
const find = (q: string) => `/search-result?q=${encodeURIComponent(q)}`;
// The store's own categories (Products > Categories in the dashboard): each opens its category page, not a search.
const cat = (name: string) => `/collections/${categorySlug(name)}`;

const WHATSAPP = 'https://wa.me/919446113511';
const INSTAGRAM = 'https://www.instagram.com/payyans_konni';
const FACEBOOK = 'https://www.facebook.com/share/1Hx8edbYff/';
const MAP = `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent('Camaleon Payyans, YMCA Building, Konni, Pathanamthitta, Kerala')}`;

const PICTURES = {
  hero: { src: hero.src, mobile: heroMobile.src, alt: 'A man and a boy in matching violet and grey sweatshirts, a "Wish you were here" sweatshirt and "07" hoodies' },
  newIn: { src: newIn.src, mobile: null, alt: 'Two pairs of linen trousers in taupe and sand, held up against a white wall: Extended Collections' },
  hoodies: { src: hoodies.src, mobile: null, alt: 'Grey half-zip sweatshirt with a violet label, on a wooden hanger' },
  all: { src: shopAll.src, mobile: null, alt: 'A beige shirt on a hanger, lowered into a white Camaleon Payyans shopping bag' },
};

export const camaleonPayyans: ClientRefine = base => ({
  ...base,
  // The retail look in Camaleon's colours: Pantone 267 C, dark violet and white.
  skin: {
    primary: '#5F259F', // Pantone 267 C
    dark: '#30134D',
    accent: '#9333CC',
    hover: '#4B1B80',
    card: '#F5F5F7',
    text: '#18121F',
    muted: '#6B6572',
    line: '#E8E4EC',
  },
  header: {
    logo: logo.src,
    logoAlt: base.name,
    // Saved in their Site settings (promo bar), which the storefront uses first; these are the defaults.
    promo: [
      { text: 'Style for Every Generation', link: SHOP },
      { text: 'Delivery across Kerala: ₹100', link: '/policies/shipping-returns' },
      { text: 'Pay online: UPI, card or net banking', link: null },
      { text: "Men's & Kids fashion since 2013", link: '/about' },
    ],
    region: '',
    nav: [
      { label: 'New In', href: NEW },
      { label: 'Casual Shirts', href: cat('Casual Shirts') },
      { label: 'Formal Shirts', href: cat('Formal Shirts') },
      { label: 'T-Shirts', href: cat('T-Shirts') },
      { label: 'Trousers', href: cat('Trousers') },
      { label: 'Jeans', href: cat('Jeans') },
      { label: 'Kids', href: cat('Kids') },
      { label: 'Hoodies & Jackets', href: cat('Hoodies & Jackets') },
      { label: 'Accessories', href: cat('Accessories') },
    ],
    searchPlaceholder: 'Search shirts, jeans, kids wear...',
  },
  home: [
    {
      kind: 'hero_image',
      // No words over it: they would cover the faces in the first photo.
      picture: PICTURES.hero,
      href: SHOP,
      cta: 'Shop Now',
    },
    // Shop by category, as the demo's card row: always these six cards of their own photos (the user's
    // choice, 18 Dec 2026), not the store's categories, even once it has products; each opens that category.
    {
      kind: 'cards',
      title: 'Shop by category',
      cards: [
        // Their categories (from the onboarding form, as the user chose them), each with a photo of theirs.
        { image: shirtsBannerMobile.src, label: 'Casual Shirts', href: cat('Casual Shirts') },
        { image: trousersTile.src, label: 'Trousers', href: cat('Trousers') },
        { image: hoodieCard.src, label: 'Hoodies & Sweatshirts', href: cat('Hoodies & Jackets') },
        { image: beltsCard.src, label: 'Belts', href: cat('Accessories') },
        { image: socksCard.src, label: 'Socks', href: cat('Accessories') },
        { image: kidsCard.src, label: 'Kids', href: cat('Kids') },
      ].map(card => ({ ...card, alt: card.label })),
    },
    // Launches, as in the demo: the store's newest products, right after the categories; until it has
    // any, two of their own. No prices: the shop hasn't given them, and a card without one shows none.
    {
      kind: 'products',
      title: 'Launches',
      fromStore: 16,
      link: NEW,
      products: [
        { id: 'cp-launch-1', image: product1.src, name: 'Cream Paisley Print Shirt', href: find('Shirts') },
        { id: 'cp-launch-2', image: product2.src, name: "Boys' Navy Printed Shirt", href: cat('Kids') },
      ].map(p => ({ ...p, brand: 'Camaleon Payyans', price: '', hover: p.image, badge: 'New In', swatches: [] })),
    },
    {
      kind: 'image_banner',
      picture: {
        src: everyOccasion.src,
        mobile: null, // the same strip on every device
        alt: "Men's & Kids Fashion: bringing you the latest trends in men's and kids' fashion, where quality, style and trust come together. Men's and kids' collections, style for everyday, every season, every occasion. Trusted since 2013: quality you can count on.",
      },
      href: SHOP,
      band: '#28193E', // the strip's own violet: on phones it sits in a band as tall as the Kerala banner
    },
    {
      kind: 'banner_grid',
      columns: 3,
      items: [
        { picture: PICTURES.newIn, title: 'New In', href: NEW, cta: 'Shop Now' },
        { picture: PICTURES.hoodies, title: 'Hoodies & Sweatshirts', href: cat('Hoodies & Jackets'), cta: 'Shop Now' },
        { picture: PICTURES.all, title: 'Shop All', href: SHOP, cta: 'Shop Now' },
      ],
    },
    // The store's own products after the newest ones (those open the home as Launches).
    { kind: 'products', title: 'More to Shop', products: [], fromStore: 16, link: SHOP },
    // size.co.uk's "Extended returns" banner, with this shop's delivery in place of returns (it takes no returns).
    {
      kind: 'grain_banner',
      background: '#3A2E52', // a muted dark violet, in the site's palette
      title: 'Delivered across Kerala',
      text: 'Delivery is ₹100 by India Post and usually takes about 5 days.',
      href: '/policies/shipping-returns',
    },
    // Shop by brand: the brands they stock (a multi-brand retailer; these are not their own labels). No links yet:
    // the store has no products of these brands, and a link to an empty page helps no one.
    {
      kind: 'brands',
      eyebrow: 'Our brands',
      title: 'Discover Your Favourite Brands',
      text: 'Your favourite fashion brands, all in one place.',
      brands: [
        { name: 'Cool Colors', logo: coolColorsLogo.src, width: coolColorsLogo.width, height: coolColorsLogo.height },
        { name: 'Minister White', logo: ministerWhiteLogo.src, width: ministerWhiteLogo.width, height: ministerWhiteLogo.height },
        { name: 'Peter England', logo: peterEnglandLogo.src, width: peterEnglandLogo.width, height: peterEnglandLogo.height },
        { name: 'Clarke Gable', logo: clarkeGableLogo.src, width: clarkeGableLogo.width, height: clarkeGableLogo.height },
        { name: 'ACCOY', logo: accoyLogo.src, width: accoyLogo.width, height: accoyLogo.height },
        { name: 'OTTO', logo: ottoLogo.src, width: ottoLogo.width, height: ottoLogo.height },
        { name: 'Jhon Kiwis', logo: jhonKiwisLogo.src, width: jhonKiwisLogo.width, height: jhonKiwisLogo.height },
        { name: 'Blue Leaf', logo: blueLeafLogo.src, width: blueLeafLogo.width, height: blueLeafLogo.height },
        { name: 'F2', logo: f2Logo.src, width: f2Logo.width, height: f2Logo.height },
        { name: 'Citrus', logo: citrusLogo.src, width: citrusLogo.width, height: citrusLogo.height },
        { name: 'Killer', logo: killerLogo.src, width: killerLogo.width, height: killerLogo.height },
        { name: 'Pan America', logo: panAmericaLogo.src, width: panAmericaLogo.width, height: panAmericaLogo.height },
      ],
    },
    // Their "Curated Branded Collections" poster, last before the footer: centred, at most 560px wide,
    // with a Shop Now button over the trousers, near the foot of the picture.
    {
      kind: 'image_banner',
      picture: { src: curated.src, mobile: null, alt: 'Curated Branded Collections: a pair of brown trousers' },
      href: SHOP,
      maxWidth: 560,
      cta: 'Shop Now',
      ctaOver: true,
    },
  ],
  // Beside the checkout's order summary: only what is true of this shop (onboarding form, 12 Dec 2026).
  // Saved in their Site settings (checkout box), which the storefront uses first; these are the defaults.
  checkoutPromises: [
    { icon: 'truck', title: 'Delivery across Kerala', text: '₹100 by India Post, about 5 days' },
    { icon: 'shield', title: 'Secure online payment', text: 'UPI, card or net banking, through Razorpay' },
    { icon: 'return', title: 'No returns or exchanges', text: 'Please check the size before you order' },
    { icon: 'support', title: 'Help on WhatsApp', text: '+91 94461 13511' },
  ],
  footer: {
    columns: [
      {
        title: 'Help',
        links: [
          // From Store details (WhatsApp number), like the Contact page.
          { label: 'WhatsApp', href: WHATSAPP, contact: 'whatsapp' },
          { label: 'Contact Us', href: '/contact' },
          { label: 'Delivery', href: '/policies/shipping-returns' },
          { label: 'No returns or exchanges', href: '/policies/shipping-returns' },
          { label: 'Track my order', href: '/track-order' },
          { label: 'FAQs', href: '/faq' },
        ],
      },
      {
        title: 'Shop',
        links: [
          { label: 'New In', href: NEW },
          { label: 'Shirts', href: find('Shirts') },
          { label: 'T-Shirts', href: cat('T-Shirts') },
          { label: 'Trousers & Jeans', href: cat('Trousers') },
          { image: kidsCard.src, label: 'Kids', href: cat('Kids') },
          { label: 'Shop All', href: SHOP },
        ],
      },
      {
        title: 'Visit us',
        links: [
          // From Store details (address), in two lines: its first two parts, then the rest.
          { label: 'Address', href: MAP, contact: 'address', line: 0 },
          { label: 'Address, line 2', href: MAP, contact: 'address', line: 1 },
          { label: 'About Us', href: '/about' },
          { label: 'Privacy Policy', href: '/policies/privacy' },
          { label: 'Terms & Conditions', href: '/policies/terms' },
        ],
      },
    ],
    pitchLead: 'Style for ',
    pitchStrong: 'Every Generation',
    copy: `${base.name}: men's & kids' fashion in Konni since 2013. Follow us for new arrivals. Read our `,
    privacyLabel: 'privacy policy',
    emailPlaceholder: '',
    rating: null,
    // Replaced by the socials in Store details (the storefront fills them from there).
    socials: [
      { network: 'instagram', label: `${base.name} on Instagram`, href: INSTAGRAM },
      { network: 'facebook', label: `${base.name} on Facebook`, href: FACEBOOK },
    ],
    copyright: `© ${new Date().getFullYear()} ${base.name}. All rights reserved.`,
    logo: { src: logoIcon.src, alt: '' },
    credit: true,
    whatsapp: '919446113511',
    region: '',
    payments: [
      { src: payGpay.src, alt: 'Google Pay (UPI)' },
      { src: payVisa.src, alt: 'Visa' },
      { src: payMastercard.src, alt: 'Mastercard' },
    ],
  },
});
