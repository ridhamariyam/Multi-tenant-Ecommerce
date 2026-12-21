# Client folders (21 Dec 2026)

**Intent.** Many clients are coming. Adding a client should mean "make their folder, register it",
never hunting through the code. Common code lives in `shared/`; everything of one client lives in
a folder named after the client. Live and the client store must not change.

**Goals.** Same client folder name in every app; one registry per app; a guide for adding a client.
**Non-goals.** No change to what any store, the demo or any dashboard shows; no deploy-setup change.
**Anti-goals.** Anything that changes live output, touches the demo (SIZE_DEMO / Slyd starter) or
needs Railway build changes.

## Approaches
1. **Per-app client folders (picked by the user, 21 Dec).** `storefront-frontend/src/clients/<client>/`,
   `admin-frontend/src/clients/<client>/`, `backend/app/clients/<client_py>/`, each next to `shared/`
   and a registry. Builds and deploys unchanged.
2. One top-level `clients/<client>/{storefront,dashboard,backend}`. Easiest to browse, but every
   Railway service's build context would change: risk to live. Rejected.

## Design
- Storefront: rename `client-1--Cameleonpayyans` to `camaleon-payyans`; registry unchanged otherwise.
- Dashboard: new `src/clients/` with `index.ts` registry (store slug -> client entry), `shared/types.ts`,
  `camaleon-payyans/` (entry only; ready for client-only dashboard changes).
- Backend: `app/clients/` package: `shared/banners.py` (the generic banner seeding command),
  `camaleon_payyans/` (banner list + pictures + the Dec 2026 production data script).
  Python names can't have hyphens, so `camaleon_payyans`. `python -m app.commands.client_banners`
  keeps working (thin forwarder) so documented live commands still run.
- Docs: `docs/adding-a-client.md`; old paths updated.

**Left to the builder.** File-level details; verification = builds, type checks, lint, tests, and
comparing the demo + Camaleon pages before/after.
