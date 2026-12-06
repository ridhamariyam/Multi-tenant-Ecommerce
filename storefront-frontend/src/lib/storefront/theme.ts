/**
 * Store themes the storefront knows how to draw.
 *
 * `street` is the Basic plan's default: a bold, product-led retail look
 * (components/street). Every other theme uses the luxe components.
 */
export const STREET_THEME = 'street';

export function isStreetTheme(theme: string | null | undefined): boolean {
  return theme === STREET_THEME;
}
