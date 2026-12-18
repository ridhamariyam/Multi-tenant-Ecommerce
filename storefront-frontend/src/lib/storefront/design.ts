/**
 * A Classic store's content: its saved design (edited in the console's Store
 * design page) or, until it saves one, its code template (src/clients/).
 *
 * Shoppers get the published design. The console's live preview opens the
 * store with ?design_preview=<token>; the middleware keeps that token in a
 * short-lived cookie and passes it on as DESIGN_PREVIEW_HEADER, and the API
 * answers with the draft only for that store's own valid token.
 */
import { headers } from 'next/headers';
import { cache } from 'react';

import { apiRequest } from '@/lib/api/client';
import { DESIGN_PREVIEW_HEADER } from '@/lib/storefront/design-preview';
import { DEMO_STORE_SLUG } from '@/lib/storefront/slydDemo';
import { sizeDemo } from '@/lib/storefront/sizeDemo';
import type { DemoBlock, SizeDemo } from '@/lib/storefront/sizeDemo';


type Store = { slug: string; subdomain?: string | null; name: string };

/** The saved design for this request's store (draft when previewing), or null. Never throws. */
export const savedDesign = cache(async (): Promise<SizeDemo | null> => {
  const token = (await headers()).get(DESIGN_PREVIEW_HEADER);
  try {
    return await apiRequest<SizeDemo | null>('/storefront/design', {
      cache: 'no-store',
      headers: token ? { 'X-Design-Preview': token } : undefined,
    });
  } catch {
    return null; // an expired preview link or an API hiccup: the code template still draws the store
  }
});

/** Blocks the brand chose to hide are left out. */
export function visibleBlocks(blocks: DemoBlock[]): DemoBlock[] {
  return blocks.filter(block => !(block as { hidden?: boolean }).hidden);
}

/** A picture bundled with the store's code template: its address changes with every build. */
function isBuildAsset(value: unknown): value is string {
  return typeof value === 'string' && /^\/(_next|server)\//.test(value);
}

/**
 * The saved design with its bundled pictures re-pointed at this build's files. A design keeps the
 * address its template picture had when it was saved; the same spot in today's template holds the
 * current one (the editor never adds, removes or moves blocks, so the spots line up). Pictures the
 * brand uploaded are never build files and are kept as they are.
 */
export function withCurrentAssets<T>(saved: T, template: unknown): T {
  if (isBuildAsset(saved)) return (isBuildAsset(template) ? template : saved) as T;
  if (Array.isArray(saved)) {
    const t = Array.isArray(template) ? template : [];
    return saved.map((item, i) => withCurrentAssets(item, t[i])) as T;
  }
  if (saved && typeof saved === 'object') {
    const t = template && typeof template === 'object' ? (template as Record<string, unknown>) : {};
    return Object.fromEntries(
      Object.entries(saved as Record<string, unknown>).map(([k, v]) => [k, withCurrentAssets(v, t[k])]),
    ) as T;
  }
  return saved;
}

/** This store's Classic content: the demo store's fixed template, the saved design, or the code template. */
export async function classicDesign(store?: Store | null): Promise<SizeDemo | null> {
  if (!store) return null;
  const template = sizeDemo(store);
  if (store.slug === DEMO_STORE_SLUG) return template; // the demo never changes
  const saved = await savedDesign();
  const content = saved ? withCurrentAssets(saved, template) : template;
  return content ? { ...content, home: visibleBlocks(content.home) } : null;
}
