# Deploying Ecomme to production (ecommee.online on Railway)

Deployed 2026-12-09: Railway project **ecommee**
(`2482c8b0-09c3-47da-b569-ff9a2823cd29`), environment **production**, workspace
"ridha mariyam's Projects" (**Hobby** plan), every service in **Singapore**
(`asia-southeast1-eqsg3a`). It's a fresh start: empty database and all-new
secrets. The November project `cliq` was deleted the same day, after its final
dump was saved to `backend/var/backups/railway-cliq-final-cliq-20261208T194248Z.dump`
(test data only). `docs/railway.md` explains the architecture (Caddy ingress,
private API, MinIO, the backup job). This file gives the exact steps.

Railway test addresses (they work before DNS is set up):
- store ingress: `https://caddy-production-6404a49b.up.railway.app`
- console: `https://console-production-b2716771.up.railway.app/admin/`

Service settings (start commands, pre-deploy, health checks, cron, region)
were applied through Railway's GraphQL API (`serviceInstanceUpdate`), because
`railway environment edit` reported "no changes" for them. The values are in §3.

| Address | What |
|---|---|
| `https://ecommee.online` | Ecomme's own site: the pricing page (step 8) and the platform store |
| `https://<store>.ecommee.online` | each client's storefront (wildcard) |
| `https://demo.ecommee.online` | the demo store, Ecommee (covered by the wildcard) |
| `https://app.ecommee.online/admin/` | merchant console, staff, and the operator console (`/admin/platform`) |
| client's own domain | Growth/Pro: added per domain on Railway (§7) |

## 1. What you must buy or set up by hand

| What | Why | Notes |
|---|---|---|
| **Railway account** (same account as before), logged in on this machine | hosts everything | **Pro** (about $20/month plus usage) is needed for clients' own domains (Hobby allows 2 custom domains per service, and the root and wildcard use both) and for volume backups. Hobby works for launch with `name.ecommee.online` only. |
| **DNS for ecommee.online** at **Hostinger** (nameservers `horizon`/`orbit.dns-parking.com`); no Cloudflare | every address points at Railway | You add the records in §6 in Hostinger's DNS Zone Editor. A CNAME on `@` is saved as an **ALIAS** record. The parking `A @ 2.57.91.91` record is deleted; the existing MX, SPF and DMARC records stay (§10 changes the SPF). |
| **Email sending account**: Brevo or Zoho ZeptoMail (recommended), or Gmail. The app sends through plain SMTP (no Resend integration), so switching provider is only a variable change | merchant emails (invites, receipts, plan and limit notices) and **shopper order emails on every plan** (placed, confirmed, shipped, delivered, when the shopper gives an email) | You set the SMTP variables in Railway yourself (§10). Sending as `noreply@ecommee.online` needs the domain records in §10. |
| **Razorpay (your own account), live keys** | clients pay you for plans | Dashboard → Settings → API keys (live). Also create webhooks (§5). The November keys were exposed in the public repo: **regenerate them**. |
| Uptime monitor (optional, free) | alerts when the site is down | for example UptimeRobot on `https://ecommee.online/health/ready` |

Keys exposed in the public repo in November (`.env.bak` in commit
`45f9f94`), which you must **rotate in each provider's dashboard** even
though this deployment doesn't reuse them: Razorpay key secret, Gmail
password, Shiprocket password. JWT secrets, database passwords and the
encryption key are all new in this deployment
(`backend/var/ecommee-production-secrets.env`).

## 2. Secrets

`backend/var/ecommee-production-secrets.env` (git-ignored, mode 600) holds
the new `JWT_SECRET`, `JWT_REFRESH_SECRET`, `SECRETS_ENCRYPTION_KEY`, MinIO
root user and password, the store-admin password and the two Razorpay webhook
secrets. Copy it into a password manager. Keep **`SECRETS_ENCRYPTION_KEY`**
apart from database backups. Then delete the file. Railway holds the live
copies as service variables. Nothing secret goes in the repo, and
`.railwayignore` keeps `backend/var/` and `.env*` out of uploads.

Never change `SECRETS_ENCRYPTION_KEY` once brands have saved payment keys:
they become unreadable.

## 3. Create the project and services

```sh
railway login                      # the Ecomme Railway account
railway init -n ecommee            # new project, environment "production"
```

Add, in the dashboard (or with `railway add`):

| Service | Source | Settings |
|---|---|---|
| Postgres | Railway template | Postgres 18 |
| Redis | Railway template | |
| minio | image `bitnamilegacy/minio:2025.5.24` | volume at `/bitnami/minio/data`; `RAILWAY_RUN_UID=0` |
| api | `backend/` | pre-deploy `python -m app.commands.migrate`; health check `/health/ready` |
| scheduler | `backend/` | start `python -m app.commands.scheduler`; 1 replica; overlap 0 |
| storefront | `storefront-frontend/` | health check `/healthz` |
| admin | `admin-frontend/` | health check `/admin/signin` |
| caddy | `deploy/railway/caddy` | public; store domains |
| console | `deploy/railway/caddy` | public; `app.ecommee.online` |
| backup | `deploy/railway/backup` | cron `30 20 * * *` (02:00 IST); restart NEVER; bucket `ecommee-backups` |

`ai-worker` is **not** created: the AI studio is parked (`FEATURE_AI_STUDIO=false`).

## 4. Variables

Shared by api and scheduler (Railway references in `${{ }}`):

```
ENVIRONMENT=production
PLATFORM_ROOT_DOMAIN=ecommee.online
STOREFRONT_URL_TEMPLATE=https://{subdomain}.{root}
CORS_ORIGINS=https://app.ecommee.online
TRUST_FORWARDED_HOST=true   # api: the storefront names the shopper's domain in X-Forwarded-Host; Caddy overwrites it (never a client's value)
DATABASE_URL=postgresql+asyncpg://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}
REDIS_URL=${{Redis.REDIS_URL}}
JWT_SECRET / JWT_REFRESH_SECRET / SECRETS_ENCRYPTION_KEY    # from §2
STORAGE_BACKEND=s3
S3_BUCKET=ecommee-media
S3_ENDPOINT_URL=http://${{minio.RAILWAY_PRIVATE_DOMAIN}}:9000
S3_PUBLIC_BASE_URL=https://ecommee.online/ecommee-media
S3_ACCESS_KEY_ID / S3_SECRET_ACCESS_KEY        # MinIO root user/password from §2
SMTP_HOST / SMTP_PORT / SMTP_SECURITY / SMTP_USERNAME / SMTP_PASSWORD   # §10; you set these
EMAIL_FROM_ADDRESS=noreply@ecommee.online     # set now; see §10 for Gmail
EMAIL_FROM_NAME=Ecommee
RAZORPAY_ENVIRONMENT=production
PRODUCTION_RAZORPAY_API_KEY / PRODUCTION_RAZORPAY_API_SECRET   # your live keys
RAZORPAY_WEBHOOK_SECRET / RAZORPAY_BILLING_WEBHOOK_SECRET      # from §2, same values in Razorpay
FEATURE_SHIPROCKET=false
FEATURE_AI_STUDIO=false
OTP_PROVIDER=msg91      # only once MSG91 is approved; otherwise leave OTP off
SEED_TENANT_NAME=Ecommee
SEED_TENANT_SLUG=ecomme
SEED_TENANT_DOMAIN=ecommee.online
SEED_ADMIN_EMAIL=<your email>
SEED_ADMIN_PASSWORD     # from §2
LOG_LEVEL=INFO
```

Never set `AI_PROVIDER=mock`, `OTP_PROVIDER=mock` or `GOOGLE_AUTH_MOCK`: the
API refuses to start with them in production, and also with
`CORS_ORIGINS=*`, weak JWT secrets or a missing encryption key. API docs
(`/docs`) are off in production.

storefront (build-time, so a change needs a redeploy):
`NEXT_PUBLIC_API_URL=https://ecommee.online/api/v1`,
`API_INTERNAL_URL=http://${{api.RAILWAY_PRIVATE_DOMAIN}}:8000/api/v1`,
`NEXT_PUBLIC_SITE_URL=https://ecommee.online`,
`NEXT_PUBLIC_MEDIA_URL=https://ecommee.online/ecommee-media`,
`NEXT_PUBLIC_RAZORPAY_KEY_ID=<live key id>`, `NEXT_PUBLIC_CURRENCY=INR`.

admin (build-time): `NEXT_PUBLIC_API_ORIGIN` = the API origin its
`/api/v1` rewrite forwards to (copy the value from the old project's admin
service, `railway variables -s admin`, swapping in the new hosts), and
`NEXT_PUBLIC_STOREFRONT_URL=https://ecommee.online`.

caddy and console: `APP_HOST=app.ecommee.online`,
`CADDY_TRUSTED_PROXIES=100.64.0.0/10`,
`STOREFRONT_UPSTREAM=${{storefront.RAILWAY_PRIVATE_DOMAIN}}:3000`,
`ADMIN_UPSTREAM=${{admin.RAILWAY_PRIVATE_DOMAIN}}:3001`,
`API_UPSTREAM=${{api.RAILWAY_PRIVATE_DOMAIN}}:8000`,
`MINIO_UPSTREAM=${{minio.RAILWAY_PRIVATE_DOMAIN}}:9000`.

backup: `DATABASE_URL`, `BACKUP_S3_*` from the bucket's credentials,
`BACKUP_KEEP_DAYS=14`.

## 5. First deploy

**Automatic (normal path):** every service is linked to GitHub
`ridhamariyam/Multi-tenant-Ecommerce`, branch `feat/ecomme-plans`. A push
builds and deploys only the services whose folder changed:

| Service | Root directory | Redeploys when this changes |
|---|---|---|
| api, scheduler | `/backend` | `/backend/**` (api's pre-deploy runs the migrations) |
| storefront | `/storefront-frontend` | `/storefront-frontend/**` |
| admin | `/admin-frontend` | `/admin-frontend/**` |
| caddy, console | `/deploy/railway/caddy` | `/deploy/railway/caddy/**` |
| backup | `/deploy/railway/backup` | `/deploy/railway/backup/**` |

Root directories and watch paths are service settings (set through Railway's
API; `railway environment edit` does not save them).

**Manual (fallback):** because each service builds from its root directory,
upload the whole repo, not one folder (the root `.railwayignore` keeps
videos and local-only files out):

```sh
railway up -s api -d          # pre-deploy runs the migrations
# wait until api is healthy, then:
railway up -s scheduler -d
railway up -s storefront -d
railway up -s admin -d
railway up -s caddy -d
railway up -s console -d
railway up -s backup -d
```

Then:

1. **Bootstrap** (once): `railway ssh -s api -- python -m app.commands.bootstrap`.
   This creates the platform tenant and its defaults (done 2026-12-09). SSH
   needs your key on the account (`railway ssh keys add`). This machine's SSH
   agent also holds a key for a different Railway account, so pass the right
   one explicitly: `SSH_AUTH_SOCK= railway ssh -i ~/.ssh/id_ed25519_railway -s api -- …`.
2. **Operator account:** (sign-up is closed by default: set `FEATURE_PUBLIC_SIGNUP=true` on the api
   service for this step, then back to `false`) register at `https://app.ecommee.online/admin/register`
   with your email, then
   `railway ssh -s api -- python -m app.commands.platform_admin grant <your email>`.
3. **Email check:** `railway ssh -s api -- python -m app.commands.smtp_check --to <your email>`.
4. **Demo store:** `railway ssh -s api -- python -m app.commands.demo_boutique`
   (Ecommee on Classic, in navy and champagne: 5 products in Shirts/Tops/Dresses with real photos,
   three video banners, COD on, delivery free from
   Rs 1,499, its own privacy/terms/shipping pages; media in
   `backend/app/commands/demo_media`).
   To put it back as seeded after a sales demo: add `--reset` (deletes only
   the brand at `demo` owned by the demo owner account, then seeds again).
5. **Razorpay webhooks** (your dashboard):
   - plan billing (subscriptions, packs): `https://ecommee.online/api/v1/billing/razorpay/webhook`
     with `RAZORPAY_BILLING_WEBHOOK_SECRET`;
   - payments on the platform's own store: the URL shown in the console under
     Payments (`…/api/v1/payments/razorpay/webhook/<tenant id>`) with
     `RAZORPAY_WEBHOOK_SECRET`.
6. **Backup:** `railway cron run -s backup --yes`, then check its log shows
   the restore drill `ok`.

## 6. Domains and SSL (DNS at Hostinger)

The custom domains are already added in Railway: caddy has `ecommee.online`
and `*.ecommee.online` (its 2 Hobby slots), console has `app.ecommee.online`.
DNS stays at **Hostinger**; there is no Cloudflare. In hPanel → Domains →
ecommee.online → **DNS / Nameservers → DNS records** (the DNS Zone Editor):

| Type | Name | Value | Why |
|---|---|---|---|
| CNAME (saved as **ALIAS**) | `@` | `vidnypq9.up.railway.app` | root domain: the pricing site |
| CNAME | `*` | `xjju7oet.up.railway.app` | every store subdomain, `demo` included |
| CNAME | `_acme-challenge` | `xjju7oet.authorize.railwaydns.net` | lets Railway issue the wildcard certificate |
| CNAME | `app` | `4cs66oza.up.railway.app` | console |
| TXT | `_railway-verify` | `railway-verify=f44b0471069c69f8c39dbe42cb9143de0cdcc8b439087deb442065f7c0aac914` | proves ownership (root and wildcard) |
| TXT | `_railway-verify.app` | `railway-verify=74469d9282f6ae979d346093b6c2ee659020767f795668ebe215b4a8c8724a46` | proves ownership (app) |
| CNAME | `www` | `xjju7oet.up.railway.app` | change the existing `www → ecommee.online` record to this, so `www` doesn't depend on the root ALIAS (it's served by the wildcard) |

Delete `A @ 2.57.91.91` (parking) before adding the `@` record, and leave
Hostinger CDN off (it creates its own root alias). Keep the MX, SPF and DMARC
records (§10 edits the SPF). Hostinger allows one ALIAS on the root; saving a
CNAME with name `@` creates it. The TXT and `_acme-challenge` records are
needed: without the TXT, Railway answers 404 even once the CNAME resolves.

The current values are always in `railway domain status <domain> -s caddy`
(or `-s console`). Railway issues and renews the three certificates by itself
once a domain verifies.

### Checking

```sh
dig +short ecommee.online A @horizon.dns-parking.com      # Railway's IPs, not 2.57.91.91
dig +short x.ecommee.online CNAME @1.1.1.1                # xjju7oet.up.railway.app.
dig +short app.ecommee.online CNAME @1.1.1.1              # 4cs66oza.up.railway.app.
dig +short TXT _railway-verify.ecommee.online @1.1.1.1
railway domain status ecommee.online -s caddy             # Verified: yes, certificate issued
railway domain status '*.ecommee.online' -s caddy
railway domain status app.ecommee.online -s console
```

Then run the health checks in §8.

**Result (2026-12-09):** the Hostinger ALIAS works. `app` verified at 13:55,
the wildcard at 14:09 and the root at 14:35 (about an hour after the records
were added), each with its own Let's Encrypt certificate.

`www.ecommee.online` answers through the wildcard and Caddy redirects it
(301) to `https://ecommee.online`, keeping the path and query (so `?ref=`
codes survive). The root comes from `ROOT_HOST` on caddy (default
`ecommee.online`).

The api, scheduler, storefront, admin, MinIO, Postgres and Redis have **no
public domain and no TCP proxy**: only caddy and console are public. Keep it
that way. The api trusts `X-Forwarded-Host` (`TRUST_FORWARDED_HOST=true`),
which is safe only because every request reaches it through Caddy, which
sets that header itself. Check after any change:
`railway status --json` lists each service's domains.

If the root ever stopped resolving (for example after a DNS host change to one
without a flattened root), serve the platform site at `www.` instead: point
`www` at the wildcard target, remove the www redirect from the Caddyfile,
register `www.ecommee.online` as a domain of the platform store, change the
URLs in the build variables, and forward the bare domain to `www`. Product
images saved before then carry the root in their address.

Email DNS records are in §10.

## 7. Clients' own domains (Growth/Pro)

**The limit:** the workspace is on Railway **Hobby**, which allows **2
custom domains per service**. The caddy service already uses both
(`ecommee.online` and `*.ecommee.online`), and console uses one
(`app.ecommee.online`). So on Hobby **no client can have their own
domain**. Every store still works on `name.ecommee.online` (the wildcard
covers all of them, with no limit). Pro allows 20 custom domains per service
(more on request).

**When the first Growth/Pro client wants their own domain:**

1. Railway dashboard → workspace "ridha mariyam's Projects" → **Settings →
   Plans → upgrade to Pro** (about $20/month, plus usage). Nothing restarts
   and no addresses change.
2. Optional, while on Pro: Postgres → Backups → turn on scheduled volume
   backups (daily). The nightly `backup` job keeps running as well.
3. For each client domain (for example `shop.client.in`):
   ```sh
   railway domain shop.client.in -s caddy --json
   ```
   Send the client the records Railway returns (a CNAME, and the
   `_railway-verify` TXT), plus our own `_ecomme-verify` TXT shown in their
   console under Store & branding → Domains. Railway issues the certificate
   once the CNAME resolves. The app's TXT check decides which brand the
   domain serves.
4. Check: `railway domain status shop.client.in -s caddy`, then open the
   domain. Store & branding shows it as verified.

A client domain that is a bare domain (`client.in`, no `www`/`shop`) needs a
DNS host that flattens a root CNAME (Cloudflare does; Railway's docs list
Hostinger, GoDaddy and Route 53 among those that don't). Otherwise use `www.`
and redirect the bare domain at their registrar. Step 7 creates a support
request ("NEEDS_OPERATOR") automatically when a client adds a domain, so
these steps aren't missed.

## 8. Health checks after each deploy

```sh
curl -fsS https://ecommee.online/health/ready        # {"status":"ok","database":"ok","redis":"ok"}
curl -fsS https://demo.ecommee.online/ -o /dev/null -w '%{http_code}\n'   # 200
curl -fsS https://app.ecommee.online/admin/signin -o /dev/null -w '%{http_code}\n'
railway logs -s api | tail                            # no errors
```

Also, in the console: Platform admin → System shows the database, Redis,
the jobs and any missing provider keys.

**Load the public pages on live, every deploy, straight after it reports
SUCCESS.** A 200 from `/health/ready` says nothing about the pages: on
2026-12-18 the plans deploy passed every local check and the health check, yet
the ecommee.online home page returned 500 (`FAQ.map is not a function`: data
exported from a `'use client'` file and used by a server page) until the next
fix. Local `next dev` renders that fine; only the production build breaks.

Load each of these in a real browser (headless Playwright is fine) on desktop
and phone widths, and fail the deploy if any page is not 200, shows
"Application error" or throws a script error:

- ecommee.online: `/` (open the pricing section and click Monthly and
  Yearly), `/try`, `/about`, `/faq`, `/contact`, `/policies/privacy`,
  `/policies/terms`
- every live client store and the demo: `/`, `/products`, a product page,
  `/cart`, `/checkout`, `/about`, `/faq`, `/contact`, the three
  `/policies/*` pages
- the console sign-in pages: `app.ecommee.online/admin/signin` and
  `/superadmin`

If the storefront changed, also compare the client stores and the demo with
full-page captures taken just before the deploy. Scroll each page to the
bottom first so lazy images load, otherwise late logos show up as false
differences.

Then `railway logs -s storefront | grep -i ERRO` must show nothing new since
the deploy.

## 9. Rollback plan

- **Bad app release:** Railway dashboard → the service → Deployments →
  *Redeploy* the previous one. Do the api first, then scheduler, storefront,
  admin. Migrations only add things, and `app.commands.migrate` skips when
  the database is newer, so the older code still starts. Never downgrade the
  schema by hand on production.
- **Bad migration or data damage:** stop api and scheduler (scale to 0),
  restore the latest dump from the backup bucket
  (`pg_restore --clean --if-exists --no-owner -d "$DATABASE_PUBLIC_URL" <dump>`,
  see `docs/railway.md` §5), redeploy the previous release, then start api
  and scheduler again.
- **The whole new deployment fails before launch:** point DNS nowhere (or
  back to parking). The old November deployment is still running on its
  Railway URLs. Nothing in it changed.
- **After launch is confirmed:** shut down the old `cliq` project in the old
  account. Its database holds only test data, and its secrets were the
  exposed ones. Take a final backup first. Removing it is your call.

## 10. Email: SMTP settings and the domain's email records

The app sends every email through plain SMTP, so any provider works by
changing variables (api **and** scheduler: the scheduler sends the queued
emails). **You set these in Railway yourself:** never paste the passwords in
chat or in the repo. Emails wait in the outbox until SMTP is set, and then go
out.

| Variable | Brevo | Zoho ZeptoMail | Gmail (app password) |
|---|---|---|---|
| `SMTP_HOST` | `smtp-relay.brevo.com` | `smtp.zeptomail.in` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` | `587` | `587` |
| `SMTP_SECURITY` | `starttls` | `starttls` | `starttls` |
| `SMTP_USERNAME` | your Brevo SMTP login (Brevo → SMTP & API) | `emailapikey` | the Gmail address |
| `SMTP_PASSWORD` | the Brevo SMTP key | the ZeptoMail SMTP password (Mail Agent → SMTP) | a 16-character app password |
| `EMAIL_FROM_ADDRESS` | `noreply@ecommee.online` | `noreply@ecommee.online` | **the Gmail address** (see below) |
| Free volume | 300 emails/day | pay as you go (credits) | about 500/day |

```sh
railway variables -s api --set SMTP_HOST=… --set SMTP_PORT=587 --set SMTP_SECURITY=starttls \
  --set SMTP_USERNAME=… --set SMTP_PASSWORD=… --set EMAIL_FROM_ADDRESS=noreply@ecommee.online
# then the same on -s scheduler, and test:
SSH_AUTH_SOCK= railway ssh -i ~/.ssh/id_ed25519_railway -s api -- python -m app.commands.smtp_check --to <you>
```

The API refuses to start with unencrypted SMTP in production. A Gmail
password that isn't a 16-character app password is also refused.

**Gmail and `noreply@ecommee.online` don't mix.** The domain publishes
DMARC `p=reject`. A free Gmail account can't DKIM-sign mail for
`ecommee.online`, so mail "from" `noreply@ecommee.online` sent through Gmail
fails DMARC and is rejected by Gmail, Outlook and Yahoo inboxes. With
Gmail, set `EMAIL_FROM_ADDRESS` to the Gmail address itself. To send as
`noreply@ecommee.online`, use Brevo or ZeptoMail (or Google Workspace) and
add the records below.

### DNS records for sending as noreply@ecommee.online

Today the zone has `TXT @ "v=spf1 -all"`, `TXT _dmarc "v=DMARC1; p=reject"`
and a null MX (`MX @ 0 .`: the domain receives no mail). They stay; only the
SPF gets the provider added. Keep exactly **one** SPF record on `@`: edit it,
don't add a second.

| Type | Name | Value | Notes |
|---|---|---|---|
| TXT | `@` | Brevo: `v=spf1 include:spf.brevo.com -all` · ZeptoMail: `v=spf1 include:zeptomail.net -all` | **edit** the existing `v=spf1 -all`: same record, provider added, `-all` kept |
| DKIM | Brevo: CNAME `brevo1._domainkey` and `brevo2._domainkey` · ZeptoMail: TXT `<selector>._domainkey` | **copy the values from the provider's domain page** | generated per account, so they can't be known in advance |
| Provider check | Brevo: TXT `@` `brevo-code:…` · ZeptoMail: CNAME bounce record (for example `bounce-zem`) | copy from the provider | proves you own the domain. A second TXT on `@` is fine; only a second *SPF* TXT is not |
| TXT | `_dmarc` | unchanged: `v=DMARC1; p=reject` | mail passes because the provider DKIM-signs as ecommee.online. Optional: add `; rua=mailto:<an inbox on another domain>` for reports (ecommee.online can't receive mail) |
| MX | `@` | unchanged: `0 .` | Brevo and ZeptoMail send with their own bounce (Return-Path) domain, so the null MX doesn't block sending. Replies to `noreply@` bounce, as intended |

Because the DMARC policy is `reject`, send a test (`smtp_check`) **after**
the DKIM records verify on the provider's page, not before: until then the
test mail is rejected.

Add them in Hostinger's DNS Zone Editor. After adding them, press
**Verify/Authenticate** on the provider's domain page, then run
`smtp_check` and look at the received email's headers: `spf=pass`,
`dkim=pass` and `dmarc=pass` (Gmail: ⋮ → Show original).

References: Brevo, [Authenticate your domain](https://help.brevo.com/hc/en-us/articles/12163873383186);
ZeptoMail, [SPF and DKIM authentication](https://www.zoho.com/zeptomail/help/spf-dkim-verification.html).
