/**
 * A client store's Classic content: the shared Slyd starter (starter.ts),
 * then that client's own refinements from its folder, if it has one
 * (registered in src/clients/index.ts). One client's changes never reach
 * another's store.
 */
import type { SizeDemo } from '@/lib/storefront/sizeDemo';

import { CLIENT_TEMPLATES } from '../index';
import { slydStarter } from './starter';

/** This store's Classic content: the starter, with its own refinements applied if it has any. */
export function storeTemplate(store: { slug: string; subdomain?: string | null; name: string }): SizeDemo {
  const starter = slydStarter(store.name);
  const key = [store.slug, store.subdomain].find(k => k && Object.hasOwn(CLIENT_TEMPLATES, k));
  const refine = key ? CLIENT_TEMPLATES[key] : undefined;
  return refine ? refine(starter) : starter;
}
