/**
 * A store's theme as data: the mirror of backend/app/themes/schemas.py
 * (ThemeDocument). The API validates every document it stores, so the
 * storefront can trust this shape; keep the two files in step.
 */

export type ThemeTemplate = 'classic' | 'modern' | 'luxe' | 'street' | 'ethnic';
export type ThemeFont = 'Inter' | 'Montserrat' | 'Playfair Display';
export type ThemeRadius = 'none' | 'small' | 'medium' | 'large' | 'pill';
export type ThemeSpacing = 'compact' | 'regular' | 'airy';

export interface ThemeTokens {
  colors: { background: string; surface: string; text: string; muted: string; accent: string };
  fonts: { heading: ThemeFont; body: ThemeFont };
  radius: ThemeRadius;
  spacing: ThemeSpacing;
}

export interface LookbookSettings {
  /** The full-screen try-the-look viewer; only ever the first section. */
  layout: 'runway';
}

export interface ProductGridSettings {
  /** null: the store's name. */
  heading: string | null;
  show_description: boolean;
  /** Shown only when no lookbook is shown above it. */
  only_without_lookbook: boolean;
}

export interface HeroSettings {
  style: 'wordmark';
  heading: string | null;
  show_category_links: boolean;
  show_description: boolean;
}

export interface QuickLinksSettings {
  label: string;
}

export interface ProductCarouselSettings {
  title: string;
  source: 'featured' | 'newest';
  link: string | null;
  hide_if_same_as_featured: boolean;
}

export interface TextBannerSettings {
  title: string;
  /** "{store}" becomes the store's name. */
  subtitle: string | null;
  link: string;
}

export interface CategoryCarouselSettings {
  title: string;
}

export interface BannerGridSettings {
  button_label: string;
}

export interface PriceGridSettings {
  title: string;
}

export interface TrendingGridSettings {
  title: string;
  link_label: string;
}

export interface FeaturedProductSettings {
  eyebrow: string;
  pairs_title: string;
}

export interface ThemeButton {
  label: string;
  link: string;
  style: 'dark' | 'light';
}

export interface ButtonRowSettings {
  buttons: ThemeButton[];
}

export type ServiceTilesSettings = Record<string, never>;

interface SectionOf<T extends string, S> {
  id: string;
  type: T;
  enabled: boolean;
  settings: S;
}

export type ThemeSection =
  | SectionOf<'lookbook', LookbookSettings>
  | SectionOf<'product_grid', ProductGridSettings>
  | SectionOf<'hero', HeroSettings>
  | SectionOf<'quick_links', QuickLinksSettings>
  | SectionOf<'product_carousel', ProductCarouselSettings>
  | SectionOf<'text_banner', TextBannerSettings>
  | SectionOf<'category_carousel', CategoryCarouselSettings>
  | SectionOf<'banner_grid', BannerGridSettings>
  | SectionOf<'price_grid', PriceGridSettings>
  | SectionOf<'trending_grid', TrendingGridSettings>
  | SectionOf<'featured_product', FeaturedProductSettings>
  | SectionOf<'button_row', ButtonRowSettings>
  | SectionOf<'service_tiles', ServiceTilesSettings>;

export type ThemeSectionType = ThemeSection['type'];

export interface ThemeDocument {
  schema_version: 1;
  template: ThemeTemplate;
  tokens: ThemeTokens;
  sections: ThemeSection[];
}
