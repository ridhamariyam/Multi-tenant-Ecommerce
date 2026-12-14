import { apiRequest } from '@/lib/api/client';
import { catalogueApi } from '@/lib/api/catalogue';
import { categorySlug } from '@/lib/catalogue/slug';
import { mediaUrl } from '@/lib/media';
import type { ProductSummaryStorefront } from '@/types/catalogue';
import type { ThemeSection } from '@/types/theme';

/**
 * Everything the home page's sections show, loaded in parallel and only for
 * the section types the published theme actually has enabled. Any request that
 * fails leaves its section out (an empty list) instead of failing the page.
 */

export interface HomeBanner {
  image: string;
  mobileImage: string | null;
  /** A video played over the picture (the picture is its poster). */
  video: string | null;
  heading: string | null;
  text: string | null;
  link: string | null;
  cta: string | null;
  alt: string;
}

export interface HomeCategory {
  id: string;
  name: string;
  href: string;
  image: string | null;
  imageAlt: string;
}

export interface HomeLook {
  id: string;
  title: string;
  description: string | null;
  cover: string | null;
  pieces: { name: string; href: string; x: number; y: number }[];
}

export interface HomeReview {
  id: string;
  rating: number;
  title: string | null;
  comment: string;
  verified: boolean;
  productName: string;
  productHref: string;
}

export interface HomeData {
  banners: HomeBanner[];
  categories: HomeCategory[];
  featured: ProductSummaryStorefront[];
  newest: ProductSummaryStorefront[];
  looks: HomeLook[];
  reviews: HomeReview[];
}

interface CmsSection {
  section_type: string;
  items: {
    image_url: string | null;
    mobile_image_url: string | null;
    video_url?: string | null;
    heading: string | null;
    text: string | null;
    link_url: string | null;
    cta_label: string | null;
    alt_text: string | null;
  }[];
}

interface LookResponse {
  id: string;
  title: string;
  description: string | null;
  cover_url: string | null;
  pins: { product_name: string; product_slug: string; x: number; y: number }[];
}

interface HighlightResponse {
  id: string;
  rating: number;
  title: string | null;
  comment: string;
  is_verified_purchase: boolean;
  product_name: string;
  product_slug: string;
}

const productHref = (slug: string) => `/products/${encodeURIComponent(slug)}`;

async function loadBanners(): Promise<HomeBanner[]> {
  const sections = await apiRequest<CmsSection[]>('/storefront/cms/home', { cache: 'no-store' }).catch(() => []);
  return sections
    .filter(section => section.section_type === 'HERO_BANNER')
    .flatMap(section => section.items)
    .filter(item => item.image_url)
    .slice(0, 8)
    .map(item => ({
      image: mediaUrl(item.image_url!),
      mobileImage: mediaUrl(item.mobile_image_url),
      video: mediaUrl(item.video_url ?? null),
      heading: item.heading,
      text: item.text,
      link: item.link_url,
      cta: item.cta_label,
      alt: item.alt_text || item.heading || '',
    }));
}

export async function loadCategories(limit: number): Promise<HomeCategory[]> {
  const page = await catalogueApi.listCategories({ page_size: 100 }).catch(() => null);
  const topLevel = (page?.items ?? []).filter(item => !item.parent_id).slice(0, limit);
  const tiles = await Promise.all(
    topLevel.map(async (category): Promise<HomeCategory | null> => {
      const products = await catalogueApi.listProducts({ category_id: category.id, page_size: 4 }).catch(() => null);
      if (!products || products.items.length === 0) return null;
      const pictured = products.items.find(product => product.primary_image) ?? null;
      return {
        id: category.id,
        name: category.name,
        href: `/collections/${encodeURIComponent(categorySlug(category.name))}`,
        image: pictured?.primary_image ? mediaUrl(pictured.primary_image.url) : null,
        imageAlt: pictured?.primary_image?.alt_text ?? category.name,
      };
    }),
  );
  return tiles.filter((tile): tile is HomeCategory => tile !== null);
}

async function loadLooks(): Promise<HomeLook[]> {
  const looks = await apiRequest<LookResponse[]>('/storefront/looks', { cache: 'no-store' }).catch(() => []);
  return looks.map(look => ({
    id: look.id,
    title: look.title,
    description: look.description,
    cover: mediaUrl(look.cover_url),
    pieces: look.pins.map(pin => ({ name: pin.product_name, href: productHref(pin.product_slug), x: pin.x, y: pin.y })),
  }));
}

async function loadReviews(limit: number): Promise<HomeReview[]> {
  const rows = await apiRequest<HighlightResponse[]>(`/reviews/highlights?limit=${limit}`, { cache: 'no-store' }).catch(
    () => [],
  );
  return rows.map(row => ({
    id: row.id,
    rating: row.rating,
    title: row.title,
    comment: row.comment,
    verified: row.is_verified_purchase,
    productName: row.product_name,
    productHref: productHref(row.product_slug),
  }));
}

export async function loadHome(sections: ThemeSection[]): Promise<HomeData> {
  const has = (type: ThemeSection['type']) => sections.some(section => section.type === type);
  const max = (type: ThemeSection['type'], fallback: number) =>
    Math.max(fallback, ...sections.filter(s => s.type === type).map(s => ('limit' in s.settings ? s.settings.limit : 0)));
  const rails = sections.filter(s => s.type === 'product_rail');
  const railLimit = (source: 'featured' | 'newest') =>
    Math.max(0, ...rails.filter(s => s.type === 'product_rail' && s.settings.source === source).map(s => (s.type === 'product_rail' ? s.settings.limit : 0)));

  const featuredLimit = railLimit('featured');
  const newestLimit = railLimit('newest');

  const [banners, categories, featuredPage, newestPage, looks, reviews] = await Promise.all([
    has('hero_slider') ? loadBanners() : Promise.resolve([]),
    has('category_grid') ? loadCategories(max('category_grid', 6)) : Promise.resolve([]),
    featuredLimit ? catalogueApi.listProducts({ featured: true, page_size: featuredLimit }).catch(() => null) : null,
    newestLimit || featuredLimit
      ? catalogueApi.listProducts({ sort: 'newest', page_size: Math.max(newestLimit, featuredLimit) }).catch(() => null)
      : null,
    has('lookbook') ? loadLooks() : Promise.resolve([]),
    has('testimonials') ? loadReviews(max('testimonials', 3)) : Promise.resolve([]),
  ]);

  const newest = newestPage?.items ?? [];
  // No featured products yet: the featured rail shows the newest ones rather than nothing.
  const featured = featuredPage?.items.length ? featuredPage.items : newest.slice(0, featuredLimit);
  return { banners, categories, featured, newest, looks, reviews };
}
