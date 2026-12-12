/**
 * A store's theme as data: the mirror of backend/app/themes/schemas.py
 * (ThemeDocument, schema 2). The API validates every document it stores, so
 * the storefront can trust this shape; keep the two files in step.
 */

export type ThemeTemplate = 'classic' | 'pulse' | 'sol' | 'loom' | 'gallery' | 'rive' | 'swell';
export type ThemeFont = 'Inter' | 'Montserrat' | 'Playfair Display' | 'Cormorant Garamond' | 'DM Sans' | 'Space Grotesk';
export type ThemeRadius = 'none' | 'small' | 'medium' | 'large' | 'pill';
export type ThemeSpacing = 'compact' | 'regular' | 'airy';

export interface ThemeTokens {
  colors: { background: string; surface: string; text: string; muted: string; accent: string };
  fonts: { heading: ThemeFont; body: ThemeFont };
  radius: ThemeRadius;
  spacing: ThemeSpacing;
}

export interface HeroSliderSettings {
  height: 'short' | 'tall';
  autoplay: boolean;
  button_label: string;
  /** slider: one at a time; split: the first two side by side; stacked: all, full width. */
  layout: 'slider' | 'split' | 'stacked';
}

export interface CategoryGridSettings {
  title: string;
  style: 'tiles' | 'circles' | 'panels';
  limit: number;
}

export interface ProductRailSettings {
  title: string;
  source: 'featured' | 'newest';
  layout: 'grid' | 'carousel';
  limit: number;
  link: string | null;
}

export interface LookbookSettings {
  title: string;
  limit: number;
}

export interface PromoBannerSettings {
  /** "{store}" in the title or text becomes the store's name. */
  title: string;
  text: string | null;
  button_label: string;
  link: string;
}

export interface TestimonialsSettings {
  title: string;
  limit: number;
}

export interface InstagramSettings {
  title: string;
  text: string | null;
}

export type TrustIcon = 'cod' | 'secure' | 'shipping' | 'whatsapp' | 'exchange' | 'quality';

export interface TrustBadgesSettings {
  items: { icon: TrustIcon; title: string; text: string | null }[];
}

export interface RichTextSettings {
  title: string | null;
  text: string | null;
  use_store_description: boolean;
}

export interface MarqueeSettings {
  text: string;
}

export interface StatsSettings {
  items: { value: string; label: string }[];
}

interface SectionOf<T extends string, S> {
  id: string;
  type: T;
  enabled: boolean;
  settings: S;
}

export type ThemeSection =
  | SectionOf<'hero_slider', HeroSliderSettings>
  | SectionOf<'category_grid', CategoryGridSettings>
  | SectionOf<'product_rail', ProductRailSettings>
  | SectionOf<'lookbook', LookbookSettings>
  | SectionOf<'promo_banner', PromoBannerSettings>
  | SectionOf<'testimonials', TestimonialsSettings>
  | SectionOf<'instagram', InstagramSettings>
  | SectionOf<'trust_badges', TrustBadgesSettings>
  | SectionOf<'rich_text', RichTextSettings>
  | SectionOf<'marquee', MarqueeSettings>
  | SectionOf<'stats', StatsSettings>;

export type ThemeSectionType = ThemeSection['type'];

export interface ThemeDocument {
  schema_version: 2;
  template: ThemeTemplate;
  tokens: ThemeTokens;
  sections: ThemeSection[];
}
