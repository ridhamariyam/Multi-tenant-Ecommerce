import { NO_FEATURES } from '@/lib/storefront/features';
import type { StorefrontBrand, StoreSite } from '@/lib/storefront/brand';
import type { HomeData } from '@/lib/storefront/home';
import { PRESETS } from '@/lib/storefront/themeFallback';
import type { ProductSummaryStorefront } from '@/types/catalogue';

/**
 * "Try Basic": what a visitor types to see their own store on the Basic plan's
 * template (Classic), exactly as a Basic store draws it. Nothing is saved:
 * the data lives in the visitor's browser, pictures as blob: URLs.
 */

export interface PreviewBanner {
  image: string;
  heading: string;
  text: string;
  cta: string;
}

export interface PreviewProduct {
  id: string;
  name: string;
  price: string;
  category: string;
  image: string;
  featured: boolean;
}

export interface PreviewStore {
  name: string;
  tagline: string;
  logo: string | null;
  primary: string;
  secondary: string;
  announcement: string;
  banners: PreviewBanner[];
  products: PreviewProduct[];
  whatsapp: string;
  phone: string;
  email: string;
  address: string;
  instagram: string;
}

/** The Basic plan's own caps, as the API enforces them (shown so nobody is surprised later). */
export const BASIC_PRODUCT_LIMIT = 50;
/** The preview draws at most this many; a real Basic store takes up to BASIC_PRODUCT_LIMIT. */
export const PREVIEW_PRODUCTS = 12;
export const PREVIEW_BANNERS = 3;

/** The template a Basic store gets (Basic has no other template and no lookbooks). */
export const BASIC_THEME = PRESETS.classic;

const S = '/images/ecommee/sample';

export const SAMPLE_STORE: PreviewStore = {
  name: 'Your Brand',
  tagline: 'Cotton shirts, tops and dresses, delivered across India.',
  logo: null,
  primary: '#0D133C',
  secondary: '#F6E4CF',
  announcement: 'Free shipping on orders over ₹1,499 | Cash on delivery available',
  banners: [
    { image: `${S}/banner-1.jpg`, heading: 'New season, new colours', text: 'Woven cotton, made for warm days.', cta: 'Shop Now' },
    { image: `${S}/banner-2.jpg`, heading: 'The shirt edit', text: 'Oversized fits in checks and stripes.', cta: 'Shop Shirts' },
  ],
  products: [
    { id: 'p1', name: 'Olive Check Shirt Dress', price: '2890', category: 'Dresses', image: `${S}/dress-1-a.jpg`, featured: true },
    { id: 'p2', name: 'Moss Stripe Oversized Shirt', price: '1990', category: 'Shirts', image: `${S}/shirt-1-a.jpg`, featured: true },
    { id: 'p3', name: 'Cocoa Stripe Loop Shirt', price: '2190', category: 'Shirts', image: `${S}/shirt-2-a.jpg`, featured: true },
    { id: 'p4', name: 'Madder Check Smock Top', price: '1690', category: 'Tops', image: `${S}/top-1-a.jpg`, featured: true },
    { id: 'p5', name: 'Lemon Stripe Shirt', price: '2190', category: 'Shirts', image: `${S}/shirt-1-b.jpg`, featured: false },
    { id: 'p6', name: 'Rose Check Top', price: '1590', category: 'Tops', image: `${S}/top-1-c.jpg`, featured: false },
  ],
  whatsapp: '',
  phone: '',
  email: '',
  address: '',
  instagram: '',
};

const slug = (value: string) =>
  value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '') || 'item';

/** Root-relative sample pictures become absolute, so the shared media helper leaves them alone. */
export function absolute(url: string, origin: string): string {
  return url.startsWith('/') ? `${origin}${url}` : url;
}

export function previewCategories(store: PreviewStore): string[] {
  const seen: string[] = [];
  for (const product of store.products) {
    const name = product.category.trim();
    if (name && !seen.some(s => s.toLowerCase() === name.toLowerCase())) seen.push(name);
  }
  return seen;
}

export function previewSite(store: PreviewStore): StoreSite {
  const parts = store.announcement
    .split('|')
    .map(part => part.trim())
    .filter(Boolean);
  return {
    tagline: store.tagline.trim() || null,
    email: store.email.trim() || null,
    phone: store.phone.trim() || null,
    whatsapp: store.whatsapp.trim() || null,
    address: store.address.trim() || null,
    socials: store.instagram.trim() ? { instagram: store.instagram.trim() } : {},
    copyright: null,
    announcement: parts.length ? { text: parts.join(' | '), link: '/products' } : null,
    announcementMessages: null,
    checkoutPromises: null,
  };
}

/** A StorefrontBrand for the brand context: only what the Classic header and footer read. */
export function previewBrand(store: PreviewStore, origin: string): StorefrontBrand {
  return {
    name: store.name.trim() || 'Your Brand',
    slug: 'preview',
    subdomain: null,
    description: store.tagline.trim() || null,
    logoUrl: store.logo ? absolute(store.logo, origin) : null,
    faviconUrl: null,
    primaryColor: store.primary,
    secondaryColor: store.secondary,
    currency: 'INR',
    theme: 'classic',
    themeDocument: BASIC_THEME,
    onlinePayments: true,
    razorpayKeyId: null,
    cashOnDelivery: false,
    platformHome: null,
    // The preview is a Basic store: guest orders only.
    customerAccounts: false,
    // The Try-Basic preview draws the store as it always has: nothing new switched on.
    features: NO_FEATURES,
    preview: false,
  };
}

export function previewHome(store: PreviewStore, origin: string): HomeData {
  const name = store.name.trim() || 'Your Brand';
  const products: ProductSummaryStorefront[] = store.products
    .filter(p => p.name.trim())
    .slice(0, PREVIEW_PRODUCTS)
    .map(p => ({
      id: p.id,
      slug: slug(p.name),
      category_id: slug(p.category),
      name: p.name.trim(),
      short_description: null,
      brand: name,
      is_featured: p.featured,
      primary_image: p.image ? { url: absolute(p.image, origin), alt_text: p.name } : null,
      price_from: p.price.trim() ? Number(p.price).toFixed(2) : null,
      price_to: null,
      on_sale: false,
      in_stock: true,
    })) as ProductSummaryStorefront[];

  const categories = previewCategories(store).map(category => {
    const first = store.products.find(p => p.category.trim().toLowerCase() === category.toLowerCase() && p.image);
    return {
      id: slug(category),
      name: category,
      href: `/collections/${slug(category)}`,
      image: first ? absolute(first.image, origin) : null,
      imageAlt: category,
    };
  });

  return {
    banners: store.banners
      .filter(b => b.image)
      .slice(0, PREVIEW_BANNERS)
      .map(b => ({
        image: absolute(b.image, origin),
        mobileImage: null,
        video: null,
        heading: b.heading.trim() || null,
        text: b.text.trim() || null,
        link: '/products',
        cta: b.cta.trim() || 'Shop Now',
        alt: b.heading || name,
      })),
    categories,
    featured: products.filter(p => p.is_featured),
    newest: [...products].reverse(),
    looks: [], // Basic has no lookbooks
    reviews: [],
  };
}

/** Messages between the Try Basic page and its preview frame (same origin only). */
export type PreviewMessage = { type: 'ecommee-preview'; store: PreviewStore } | { type: 'ecommee-preview-ready' };
