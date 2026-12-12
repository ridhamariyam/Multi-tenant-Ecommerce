import type { CSSProperties } from 'react';

import type { ThemeRadius, ThemeSpacing, ThemeTokens } from '@/types/theme';

/**
 * A theme's design tokens as CSS custom properties, set once on the page
 * shell. The theme components read the --t-* names; the shared pages
 * (product, listing, cart, checkout) read the older --cliq-* / --ink names,
 * so those are mapped from the same tokens and every page wears the template.
 *
 * The store's own colours (Customise store) win over the template's: primary
 * replaces the accent (buttons, links, prices on sale), secondary the surface;
 * a dark primary also colours Classic's header and footer (--t-brand-dark).
 */

const RADIUS: Record<ThemeRadius, string> = {
  none: '0px',
  small: '4px',
  medium: '10px',
  large: '18px',
  pill: '999px',
};

/** Vertical rhythm between home sections. */
const SPACING: Record<ThemeSpacing, string> = {
  compact: 'clamp(28px, 4vw, 48px)',
  regular: 'clamp(40px, 6vw, 72px)',
  airy: 'clamp(52px, 8vw, 104px)',
};

const fontStack = (font: string, fallback: string) => `'${font}', ${fallback}`;

/** "#rrggbb" → readable text colour on it (black or white). */
export function onColour(hex: string): string {
  const value = hex.replace('#', '');
  const [r, g, b] = [0, 2, 4].map(i => parseInt(value.slice(i, i + 2), 16) / 255);
  const lin = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const luminance = 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
  return luminance > 0.45 ? '#111111' : '#ffffff';
}

const luminanceOf = (rgb: number[]) => {
  const lin = (c: number) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);
  const [r, g, b] = rgb.map(c => lin(c / 255));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};

/**
 * Text on the accent colour, Classic's way: a deep shade of the accent itself
 * (17% accent, rest black: #eee4d2 → #282620) when that reads well enough
 * (contrast ≥ 4.5), otherwise plain black or white.
 */
export function accentInk(hex: string): string {
  const value = hex.replace('#', '');
  const rgb = [0, 2, 4].map(i => parseInt(value.slice(i, i + 2), 16));
  const shade = rgb.map(c => Math.round(c * 0.17));
  const [hi, lo] = [luminanceOf(rgb), luminanceOf(shade)];
  if ((hi + 0.05) / (lo + 0.05) >= 4.5) return `#${shade.map(c => c.toString(16).padStart(2, '0')).join('')}`;
  return onColour(hex);
}

export function themeStyle(
  tokens: ThemeTokens,
  brand: { primaryColor: string | null; secondaryColor: string | null } | null,
): CSSProperties {
  const { colors } = tokens;
  const accent = brand?.primaryColor || colors.accent;
  const surface = brand?.secondaryColor || colors.surface;
  const heading = fontStack(tokens.fonts.heading, (tokens.fonts.heading === 'Playfair Display' || tokens.fonts.heading === 'Cormorant Garamond') ? 'Georgia, serif' : 'Helvetica, Arial, sans-serif');
  const body = fontStack(tokens.fonts.body, 'Helvetica, Arial, sans-serif');
  const radius = RADIUS[tokens.radius];

  return {
    '--t-bg': colors.background,
    '--t-surface': surface,
    '--t-text': colors.text,
    '--t-muted': colors.muted,
    '--t-accent': accent,
    '--t-on-accent': onColour(accent),
    '--t-accent-ink': accentInk(accent),
    '--t-line': `color-mix(in srgb, ${colors.text} 12%, transparent)`,
    '--t-font-heading': heading,
    '--t-font-body': body,
    '--t-radius': radius,
    '--t-radius-card': tokens.radius === 'pill' ? RADIUS.large : radius,
    '--t-section-gap': SPACING[tokens.spacing],
    // Classic's dark header and footer wear the brand's own colour when white text reads on it.
    // Its text logo then takes the secondary colour (or white), not the accent it would vanish into.
    ...(brand?.primaryColor && onColour(brand.primaryColor) === '#ffffff'
      ? { '--t-brand-dark': brand.primaryColor, '--t-logo': brand.secondaryColor || '#ffffff' }
      : {}),
    // The shared pages' names, from the same tokens.
    '--cliq-midnight-navy': accent,
    '--cliq-midnight': accent,
    '--cliq-champagne-gold': surface,
    '--cliq-champagne': surface,
    '--cliq-ivory': colors.background,
    '--cliq-ivory-deep': surface,
    '--ink': colors.text,
    '--ink-soft': `color-mix(in srgb, ${colors.text} 78%, ${colors.background})`,
    '--muted': colors.muted,
    '--line': `color-mix(in srgb, ${colors.text} 12%, transparent)`,
    '--card': surface,
    '--card-deep': `color-mix(in srgb, ${surface} 85%, ${colors.text})`,
    '--cream': colors.background,
    '--font-family-base': body,
    '--font-family-title': heading,
    '--radius-sm': radius === '0px' ? '0px' : `min(${radius}, 10px)`,
    '--radius-md': radius === '0px' ? '0px' : `min(${radius}, 16px)`,
    '--radius-lg': radius === '0px' ? '0px' : `min(${radius}, 24px)`,
    background: colors.background,
    color: colors.text,
    fontFamily: body,
  } as CSSProperties;
}
