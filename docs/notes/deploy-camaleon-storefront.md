# Deploying feat/camaleon-storefront (after plans-doc)

Production is at `10bd7e0` (plans-doc + FAQ fix + referral switch + Basic billing in setup), schema
`f3a5b7c9d1e3`. This release adds two migrations, run by the api's pre-deploy
step (`python -m app.commands.migrate`):

- `a1c3e5f7b9d2`: `gst_settings.gst_enabled` defaults to false for new rows.
  Existing rows keep their value.
- `b2d4f6a8c0e1`: `cms_site_settings.announcement_messages` and
  `checkout_promises` (JSONB, NULL = keep today's look), `stores.design_managed`
  (false; set true for subdomain `camaleonpayyans`).

Both only add things, so the previous code still runs on the new schema.

The data steps are in `backend/app/clients/camaleon_payyans/data_2026_12/`. Build the script with
`python backend/app/clients/camaleon_payyans/data_2026_12/build.py`, then run it in the api service:

```sh
SSH_AUTH_SOCK= railway ssh -s api -i ~/.ssh/id_ed25519_railway -- \
  sh -c "PHASE=<hsn|camaleon> MODE=<dry|apply|undo> python - <<'X'
$(cat backend/app/clients/camaleon_payyans/data_2026_12/prod_data.built.py)
X"
```

`dry` rolls back, `apply` commits once (a second apply refuses), and `undo`
restores the snapshot that apply saved in `platform_audit_events`.

## Order

1. Run `git fetch` and check that `origin/main` is still `10bd7e0`.
2. Take fresh live captures of Slyd and Camaleon (scroll each page to the
   bottom first).
3. Back up the database: `railway cron run -s backup --yes`. Wait for
   `restore_drill ... result="ok"` in `railway logs -s backup`.
4. Write down the current SUCCESS deployments of api, scheduler, admin and
   storefront.
5. `PHASE=slydgst` dry, then apply: Slyd's GST switch off (2026-12-19 decision:
   no GST on Basic, so no HSN codes are written). This must happen before the
   push, because the new code refuses GST items without HSN at checkout.
6. Push main to the branch head. Wait for api, scheduler, admin and storefront
   to report SUCCESS. `alembic_version` should then be `b2d4f6a8c0e1`.
7. `PHASE=camaleon` dry, then apply.
8. Run the checks in docs/deploy.md §8: every ecommee.online page and both
   stores, on desktop and phone. Slyd must match the step 2 captures; Camaleon
   may change only as agreed. Check the storefront logs.

## Rollback

- **A page errors after step 6:** redeploy the step 4 deployments (api first).
  The schema stays; migrate skips when the database is newer.
- **Camaleon content is wrong:** `PHASE=camaleon MODE=undo`. Uploaded logo files
  stay in the bucket, unused.
- **Slyd HSN:** keep it. The old code ignores it; `PHASE=hsn MODE=undo` is there
  if needed.
- **Data damage:** restore the step 3 dump (docs/deploy.md §9).
