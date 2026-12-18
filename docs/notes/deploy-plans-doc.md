# Deploying feat/plans-doc (Basic / Pro / Custom)

Production is at migration `b9e3d5f7a1c2` with the hotfix `7456539` (stores in
setup are not on a trial). This release adds three migrations, and the api's
pre-deploy step runs them (`python -m app.commands.migrate`):

| Revision | What it does |
|---|---|
| `d1e3f5a7b9c1` | Plan prices and limits per the document. Copies the old plan rows to `plan_catalogue_backup_20261217` first. Adds `billing_exempt` and `feature_overrides`, and marks the demo exempt. Gives demo and camaleonpayyans the overrides `whatsapp_order_button=false`, `powered_by_footer=false`, `coupons=true`. Moves Growth stores to Pro (production has none). |
| `e2f4a6b8c0d2` | Adds `store_setups`, `change_requests`, `team_notifications` and `salespeople`, pause and ads columns, and cart contact. Puts Camaleon in setup with its deadline on 22 Dec. |
| `f3a5b7c9d1e3` | Puts Pro on sale. |

Every new required column has a server default, so the old code still runs
on the new schema.

## Before

1. Run `git fetch` and check that `origin/main` is still `7456539`, so nothing
   new has landed.
2. Back up the database: `railway cron run -s backup --yes`, then
   `railway cron list -s backup` until the run says the restore drill is
   `ok`. Write down the dump name (`db/cliq-<UTC>.dump`).
3. Read the live rows for Slyd and Camaleon (plan, status, provider,
   setup-fee date, overrides) so they can be compared afterwards.

## Deploy

4. Fast-forward `main` to `feat/plans-doc` and push. The watch paths rebuild
   api, scheduler, admin **and storefront** (this time the storefront has
   changed).
5. Wait for all four to report SUCCESS. The api's pre-deploy runs the three
   migrations. Check with `SELECT version_num FROM alembic_version`, which
   should return `f3a5b7c9d1e3`.

## After: checks on production

6. Slyd and Camaleon storefronts, home, product, cart and checkout on desktop
   and mobile: same as the "before" captures (`snap/compare.py`).
7. Camaleon:
   - `billing_exempt=false`, provider `manual`, stage `IN_SETUP`, deadline
     22 Dec, 0/1 revisions.
   - Overrides as above.
   - Its dashboard shows "In setup", with no "trial" anywhere.
   - Not paused.
8. Slyd: `billing_exempt=true`, LIVE, never paused.
9. ecommee.online pricing:
   - Basic ₹699 and Pro ₹1,499; the Custom card.
   - Toggle shows "2 months free till 31 Dec".
   - The FAQ is there.
10. Scheduler logs show the `yearly-offer` and `missed-payments` jobs running.

## Rollback

**A. Code only (first choice, minutes).** Railway → each of api, scheduler,
admin and storefront → Deployments → *Redeploy* the one before. Or:
`git revert` the merge, then push. The schema stays at `f3a5b7c9d1e3`, and
`app.commands.migrate` skips when the database is newer, so the old api
starts. One leftover: the plan rows keep the new prices, and Pro stays on
sale. If that matters, also run step B's data part.

**B. Code and schema (only if A isn't enough).** After A, run this from the
api shell (`SSH_AUTH_SOCK= railway ssh -s api -i ~/.ssh/id_ed25519_railway`):

```sh
alembic downgrade b9e3d5f7a1c2
```

- This restores the plan rows and subscriptions from
  `plan_catalogue_backup_20261217`.
- It drops the new tables. **Anything entered after the deploy is lost**:
  change requests, team inbox items, salespeople, setup stages and ads IDs.
  Copy them out first if they matter.
- Camaleon keeps its hotfix behaviour, because that is code, not schema.

**C. Last resort.** Restore the dump from step 2 (see `docs/railway.md` §5).

## Follow-up: referral switch (`hotfix/referral-switch`)

plans-doc reached main (`8de057b`) before this was ready, so it ships as a
follow-up push. No migration, no data change.

- New switch `FEATURE_REFERRALS`, **off by default**. Do not set it on Railway.
  While off: the `referrals` scheduler job is not scheduled and `settle()`
  does nothing (no refunds, no period extensions); `GET /brand/referrals`
  answers 403 FEATURE_DISABLED; the console's "Refer a brand" card is hidden
  (`GET /platform/flags` → `referrals: false`). Brands that sign up with a
  `?ref=` link are still recorded, so nothing is lost.
- Deploy: back up first, push, wait for api, scheduler and admin SUCCESS.
- Check: `GET /api/v1/platform/flags` shows `"referrals": false`; the
  scheduler's start-up log lists no `referrals` job; Billing on Camaleon shows
  no referral card; `SELECT status, count(*) FROM referral_rewards GROUP BY 1`
  is the same before and after.
- Rollback: redeploy the previous api/scheduler/admin deployment.
