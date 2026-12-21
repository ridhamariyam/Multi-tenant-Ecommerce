# Client Folders Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every app has `clients/shared/` + `clients/<client>/` + a registry; Camaleon's files live in its folders.
**Architecture:** Pure moves/renames plus one generic backend command; no output changes.
**Tech Stack:** Next.js (storefront, console), FastAPI/Python (backend).
**Spec:** docs/superpowers/specs/2026-12-21-client-folders-design.md

## Global Constraints
- Client folder name: `camaleon-payyans` (TS apps), `camaleon_payyans` (Python). Registry key = store slug `camaleonpayyans`.
- Never edit SIZE_DEMO, the Slyd starter or the demo branch. No Dockerfile / Railway changes.
- `python -m app.commands.client_banners camaleonpayyans [--replace]` must keep working.

## Review Focus
- Storefront imports of client pictures after the rename: `next build` must pass and Camaleon pages render the same pictures.
- Backend image contains the moved JPGs (they sit under `app/`, which the Dockerfile copies): test reads each banner file.
- Unknown slug to the banner command: argparse refuses it (choices from registry).
- build.py of the Dec data script resolves the logo from the new storefront path.

---

### Task 1: Storefront rename
- [ ] `git mv storefront-frontend/src/clients/client-1--Cameleonpayyans storefront-frontend/src/clients/camaleon-payyans`; update `clients/index.ts` import + header comment.
- [ ] Verify: `npx tsc --noEmit`, `npm run lint`, `npx next build` pass. Commit.

### Task 2: Backend client package
**Files:** create `backend/app/clients/{__init__,shared/__init__,shared/banners,camaleon_payyans/__init__}.py`; move `commands/client_media/camaleonpayyans/*.jpg` -> `clients/camaleon_payyans/media/`; move `deploy/data/2026-12-camaleon/*` -> `clients/camaleon_payyans/data_2026_12/`; `commands/client_banners.py` becomes a forwarder to `app.clients.shared.banners.main`.
**Interfaces:** `app.clients.Client(slug: str, folder: Path, banners: list[tuple[str, str]])`; `app.clients.CLIENTS: dict[str, Client]`.
- [ ] Test `backend/tests/clients/test_client_folders.py`: every registered client's banner files exist and are JPEGs; registry key `camaleonpayyans` present; `client_banners.main` is `shared.banners.main`.
- [ ] Implement; fix build.py paths; run test + ruff. Commit.

### Task 3: Dashboard registry
- [ ] Create `admin-frontend/src/clients/{index.ts,shared/types.ts,camaleon-payyans/index.ts}` (`ClientDashboard = { name: string }`, `CLIENT_DASHBOARDS: Record<string, ClientDashboard>`, `clientDashboard(slug)`), with a vitest for the lookup.
- [ ] Verify: tsc, lint, vitest (Node 22). Commit.

### Task 4: Docs
- [ ] `docs/adding-a-client.md`; update `docs/notes/deploy-camaleon-storefront.md` paths. Commit.
- [ ] Final: demo + Camaleon pages compared before/after on local build.
