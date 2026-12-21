/**
 * Client dashboards: one folder per client, code shared by all of them in shared/.
 *
 *   src/clients/
 *     index.ts                 this registry: store slug -> the client's dashboard entry
 *     shared/types.ts          ClientDashboard
 *     <client-name>/index.ts   one client (e.g. camaleon-payyans/): their entry, and
 *                              any screen or change made only for them
 *
 * Every client uses the same dashboard (src/features/, src/layouts/); what they see
 * differs by plan and by the switches saved for their store. Put code here only when
 * it is for one client alone. The same client folder name is used in the storefront
 * (storefront-frontend/src/clients/) and the backend (backend/app/clients/, with _).
 *
 * To add a client: see docs/adding-a-client.md.
 */
import { camaleonPayyans } from './camaleon-payyans';
import type { ClientDashboard } from './shared/types';

export type { ClientDashboard } from './shared/types';

export const CLIENT_DASHBOARDS: Record<string, ClientDashboard> = {
  camaleonpayyans: camaleonPayyans,
};

/** The client entry for a store slug, or undefined for a store without one. */
export function clientDashboard(slug: string | null | undefined): ClientDashboard | undefined {
  return slug ? CLIENT_DASHBOARDS[slug] : undefined;
}
