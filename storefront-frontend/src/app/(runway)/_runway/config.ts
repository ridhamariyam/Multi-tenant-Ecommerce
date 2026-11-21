/**
 * The runway's looks.
 *
 * The backend has no "look" entity, so a look is curated here: a model
 * cut-out plus up to three catalogue products, referenced by slug. Product
 * names, prices, options and stock are read live from
 * `/storefront/products/by-slug/:slug`; a slug that does not resolve is
 * skipped, so a deleted product never breaks the page.
 *
 * `pin` is where that piece's numbered dot sits on the model, as
 * [left %, top %] of the figure box. `tag` shows a small swing tag ("New").
 */

export interface RunwayPieceConfig {
  slug: string;
  pin?: [number, number];
  tag?: string;
}

export interface RunwayLookConfig {
  name: string;
  /** Transparent-background full-body cut-out, ~9:16. */
  model: { src: string; srcLarge: string };
  pieces: RunwayPieceConfig[];
}

/* Plain mannequin drawings shipped with the app (public/images/demo): never photos of real people or products. */
const model = (n: number) => ({ src: `/images/demo/look-${n}.svg`, srcLarge: `/images/demo/look-${n}.svg` });

/** Default pin spots for pieces 1–3: top, middle, lower. */
export const DEFAULT_PINS: [number, number][] = [
  [50, 28],
  [48, 58],
  [45, 88],
];

/*
 * The platform demo store's sample catalogue (backend/app/commands/seed_demo_store.py).
 * Only that store shows these looks (/storefront/home says so); every other
 * brand shows its own published lookbooks or, with none, a product grid.
 * Pins: outer layer on the chest, tee at the collar, shoes at the feet.
 */
const LAYER: [number, number] = [50, 36];
const TEE: [number, number] = [47, 21];
const SHOES: [number, number] = [45, 95];

export const RUNWAY_LOOKS: RunwayLookConfig[] = [
  {
    name: 'The City Edit',
    model: model(1),
    pieces: [{ slug: 'sand-crew-sweatshirt', pin: LAYER }, { slug: 'reign-graphic-tee', pin: TEE }, { slug: 'dune-low-sneaker', pin: SHOES }],
  },
  {
    name: 'Gallery Opening',
    model: model(2),
    pieces: [{ slug: 'star-graphic-hoodie', pin: LAYER, tag: 'New' }, { slug: 'reign-graphic-tee', pin: TEE }, { slug: 'court-classic-sneaker', pin: SHOES }],
  },
  {
    name: 'Weekend Green',
    model: model(3),
    pieces: [{ slug: 'varsity-hoodie', pin: LAYER }, { slug: 'reign-graphic-tee', pin: TEE }, { slug: 'court-classic-sneaker', pin: SHOES, tag: 'New' }],
  },
  {
    name: 'Studio Day',
    model: model(4),
    pieces: [{ slug: 'star-graphic-hoodie', pin: LAYER }, { slug: 'reign-graphic-tee', pin: TEE }, { slug: 'dune-low-sneaker', pin: SHOES }],
  },
  {
    name: 'Sand & Stone',
    model: model(5),
    pieces: [{ slug: 'sand-crew-sweatshirt', pin: LAYER }, { slug: 'reign-graphic-tee', pin: TEE }, { slug: 'court-classic-sneaker', pin: SHOES }],
  },
  {
    name: 'Monochrome',
    model: model(6),
    pieces: [{ slug: 'statement-hoodie', pin: LAYER }, { slug: 'reign-graphic-tee', pin: TEE }, { slug: 'noir-leather-sneaker', pin: SHOES }],
  },
];

export const RUNWAY_COPY = {
  title: 'Try the Look.',
};

const NUMBER_WORDS = ['No', 'One', 'Two', 'Three', 'Four', 'Five', 'Six', 'Seven', 'Eight', 'Nine', 'Ten', 'Eleven', 'Twelve'];

/** "Two looks, styled head to toe…" for the looks actually shown (mirrors the API's looks_subtitle). */
export function looksSubtitle(count: number): string {
  const number = count >= 0 && count < NUMBER_WORDS.length ? NUMBER_WORDS[count] : String(count);
  return `${number} ${count === 1 ? 'look' : 'looks'}, styled head to toe. Tap a pin to see the piece.`;
}
