/**
 * Colour suggestions picked from a logo, for the Customise store screen.
 *
 * Pure functions over RGBA pixel data (no DOM), so they are unit-tested;
 * `paletteFromImage` is the thin browser wrapper that draws the logo on a
 * small canvas and reads its pixels.
 */

export type Rgb = [number, number, number];

const toHex = ([r, g, b]: Rgb) => `#${[r, g, b].map((v) => Math.round(v).toString(16).padStart(2, "0")).join("")}`;

export function hexToRgb(hex: string): Rgb {
  const n = parseInt(hex.replace("#", ""), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

/** Lightness 0–1 and saturation 0–1 (HSL). */
function lightnessSaturation([r, g, b]: Rgb): [number, number] {
  const max = Math.max(r, g, b) / 255;
  const min = Math.min(r, g, b) / 255;
  const l = (max + min) / 2;
  const s = max === min ? 0 : (max - min) / (1 - Math.abs(2 * l - 1));
  return [l, s];
}

const distance = (a: Rgb, b: Rgb) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);

/**
 * The logo's main colours, most used first, as hex. Transparent pixels and
 * near-white/near-black/grey pixels (backgrounds, outlines) are skipped, and
 * colours too close to one already picked are merged into it.
 */
export function dominantColours(pixels: Uint8ClampedArray | number[], max = 4): string[] {
  const buckets = new Map<number, { count: number; sum: Rgb }>();
  for (let i = 0; i + 3 < pixels.length; i += 4) {
    const rgb: Rgb = [pixels[i], pixels[i + 1], pixels[i + 2]];
    if (pixels[i + 3] < 128) continue;
    const [l, s] = lightnessSaturation(rgb);
    if (l > 0.93 || l < 0.07 || s < 0.15) continue;
    // 4 bits per channel: 4,096 buckets.
    const key = ((rgb[0] >> 4) << 8) | ((rgb[1] >> 4) << 4) | (rgb[2] >> 4);
    const bucket = buckets.get(key) ?? { count: 0, sum: [0, 0, 0] as Rgb };
    bucket.count += 1;
    bucket.sum = [bucket.sum[0] + rgb[0], bucket.sum[1] + rgb[1], bucket.sum[2] + rgb[2]];
    buckets.set(key, bucket);
  }
  const ranked = [...buckets.values()]
    .sort((a, b) => b.count - a.count)
    .map((b) => b.sum.map((v) => v / b.count) as Rgb);
  const picked: Rgb[] = [];
  for (const colour of ranked) {
    if (picked.every((p) => distance(p, colour) > 60)) picked.push(colour);
    if (picked.length === max) break;
  }
  return picked.map(toHex);
}

/** A soft background made from a brand colour: the colour mixed into white. */
export function lightTint(hex: string, amount = 0.92): string {
  const rgb = hexToRgb(hex);
  return toHex(rgb.map((v) => v + (255 - v) * amount) as Rgb);
}

/** WCAG contrast ratio between two hex colours. */
export function contrast(a: string, b: string): number {
  const lum = (hex: string) => {
    const [r, g, b2] = hexToRgb(hex).map((v) => {
      const c = v / 255;
      return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b2;
  };
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** A suggested pair: the button/link colour and a soft background. */
export interface Suggestion {
  primary: string;
  secondary: string;
}

/**
 * Suggestions from the logo's colours. Only colours that read well as a
 * button on white text (contrast ≥ 3) become a primary; the secondary is a
 * light tint of it.
 */
export function suggestionsFrom(colours: string[]): Suggestion[] {
  return colours
    .filter((c) => contrast(c, "#ffffff") >= 3)
    .map((primary) => ({ primary, secondary: lightTint(primary) }));
}

/** Browser only: read a logo (a File or a URL) and return its colour suggestions. */
export async function paletteFromImage(source: File | string): Promise<Suggestion[]> {
  const url = typeof source === "string" ? source : URL.createObjectURL(source);
  try {
    const img = new Image();
    img.crossOrigin = "anonymous";
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve();
      img.onerror = () => reject(new Error("Could not read the logo"));
      img.src = url;
    });
    const size = 64;
    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext("2d");
    if (!ctx) return [];
    ctx.drawImage(img, 0, 0, size, size);
    return suggestionsFrom(dominantColours(ctx.getImageData(0, 0, size, size).data));
  } catch {
    // A logo on another host without CORS can't be read: no suggestions, nothing breaks.
    return [];
  } finally {
    if (typeof source !== "string") URL.revokeObjectURL(url);
  }
}
