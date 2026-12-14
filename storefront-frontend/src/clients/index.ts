/**
 * Client stores: one folder per client, code shared by all of them in shared/.
 *
 *   src/clients/
 *     index.ts                    this registry: store slug -> the client's refinement
 *     shared/                     common to every client store
 *       starter.ts                the Slyd starter every Basic store begins with
 *       storeTemplate.ts          starter + the store's own refinement
 *       types.ts                  ClientRefine
 *       payments/                 payment-method icons (Visa, Google Pay, ...)
 *     client-<n>--<Name>/         one client: everything that is theirs
 *       template.ts               their refinement of the starter
 *       *.jpg                     their pictures (web-sized; imported, so bundled)
 *       originals/                files they sent; never imported, never shipped
 *
 * The Classic components (src/components/classic/) and the demo store
 * (src/lib/storefront/sizeDemo.ts) stay where they are: shared by every store.
 *
 * To add a client: make client-<n>--<Name>/template.ts exporting a
 * ClientRefine, and register it below under the store's slug (or subdomain).
 */
import { camaleonPayyans } from './client-1--Cameleonpayyans/template';
import type { ClientRefine } from './shared/types';

export type { ClientRefine } from './shared/types';

export const CLIENT_TEMPLATES: Record<string, ClientRefine> = {
  camaleonpayyans: camaleonPayyans,
};
