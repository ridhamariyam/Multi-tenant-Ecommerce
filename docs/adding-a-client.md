# Adding a client

Every client store uses the same code. Only what is theirs alone lives in a
folder named after the client, next to a `shared/` folder that every client
uses. The same name is used in all three apps:

| App | Shared code | One client's folder | Registry |
|---|---|---|---|
| Storefront | `storefront-frontend/src/clients/shared/` | `storefront-frontend/src/clients/camaleon-payyans/` | `storefront-frontend/src/clients/index.ts` |
| Dashboard | `admin-frontend/src/clients/shared/` | `admin-frontend/src/clients/camaleon-payyans/` | `admin-frontend/src/clients/index.ts` |
| Backend | `backend/app/clients/shared/` | `backend/app/clients/camaleon_payyans/` | `backend/app/clients/__init__.py` |

Folder names are the client's name in lower case with hyphens (`camaleon-payyans`);
Python names can't have hyphens, so the backend uses underscores
(`camaleon_payyans`). Each registry is keyed by the store's slug
(`camaleonpayyans`).

The demo store (`demo`, the Slyd template in `storefront-frontend/src/lib/storefront/sizeDemo.ts`)
and the Slyd starter (`storefront-frontend/src/clients/shared/starter.ts`) are shared:
never change them for one client.

## Steps

1. **Storefront** (only if the client gets their own look). Make
   `storefront-frontend/src/clients/<client-name>/template.ts` exporting a
   `ClientRefine` (copy `camaleon-payyans/template.ts` as a start). Put their
   web-sized pictures next to it and the files they sent in `originals/` (never
   imported, so never shipped). Register it in `src/clients/index.ts` under the
   store slug.
2. **Dashboard** (only for something made for this client alone). Make
   `admin-frontend/src/clients/<client-name>/index.ts` exporting a
   `ClientDashboard` and register it in `src/clients/index.ts`. Plan features
   and per-store switches are not client code: they are set from the super-admin
   console and saved in the database.
3. **Backend** (only for their banners or data scripts). Make
   `backend/app/clients/<client_name>/__init__.py` with a `CLIENT = Client(...)`,
   their pictures in `media/`, one-off production scripts in `data_<yyyy>_<mm>/`
   (built files `*.built.py` are git-ignored). Register it in
   `backend/app/clients/__init__.py`. Seed their banners with
   `python -m app.clients.shared.banners <store slug>`.
4. Run the checks: storefront `tsc` + `next build`, dashboard `vitest`
   (Node 22), backend `scripts/test.sh tests/clients`.

Something every client should get goes in `shared/` (or the normal app code),
never copied into each client folder.
