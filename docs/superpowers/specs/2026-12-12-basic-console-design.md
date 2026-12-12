# Basic console: minimal, direct menu (design)

Approved by the user 2026-12-12 ("yes please and basic dont have multi brand option").

## Why
Basic owners are small shops (e.g. Camaleon Payyans), often on a phone. Today every
plan sees the same 24-page menu in 6 groups, including pages Basic has not paid for.
A Basic owner should find everything Basic promises without hunting, and see nothing else.

## Who counts as Basic
A brand whose effective plan has **no plan features switched on** (Basic's feature set is
empty). This covers the BASIC plan and Custom quotes built on Basic (Alzam's ₹699 store).
Unknown plan (billing not loaded, staff without billing access) = full menu, as today's
`planAllows` treats unknown as allowed.

## The Basic menu (flat, no group headings)
| Entry | Opens | Tabs on the page (sub-nav strip) |
|---|---|---|
| Home | `/` | Dashboard · Setup checklist (until done) |
| Orders | `/orders` | |
| Products | `/products` | Products · Categories · Stock |
| Customers | `/customers` | |
| Coupons | `/coupons` | |
| Reviews | `/reviews` | |
| My store | `/customise` | Look & banners · Store details · Website pages |
| Payments | `/payments` | Payments received · Cash on delivery · Online payments (Razorpay keys) |
| Delivery | `/delivery` | |
| GST & invoices | `/gst` | |
| Plan & billing | `/billing` | |

Profile and Sign out stay at the bottom. Each entry keeps today's permission rules.

## Hidden on Basic
Reports & analytics, Email campaigns, Lookbooks, AI studio, Team, Staff & permissions,
Activity log, Return reasons, and Integrations as a page (its Razorpay panel is reached as
Payments → Online payments, which shows only that panel on Basic).
Opening a hidden page's address directly shows a short "Upgrade to Pro" notice with a
link to Plan & billing, not the page.

## No multi-brand on Basic
- Sidebar: no "Switch brand" button while a Basic brand is open.
- Brands page: no "create another brand" for an account that already owns a Basic brand.
- API: `POST /brands/register` (self-serve) refuses a second brand for an account that owns
  a Basic brand. The platform team's "Set up a client store" is not affected.

## Not changing
Pro/Growth menus, the storefront, any screen's contents except: Integrations on Basic
(Razorpay panel only) and the Setup checklist moving under Home.

## Approaches considered
1. **Basic-only menu config + sub-nav tabs over existing pages (chosen).** One list of
   entries for Basic, each mapping to existing routes; a tab strip links sibling routes.
   Small, reuses every screen, Pro untouched.
2. Merge screens into new combined pages (Products+Categories+Stock in one component).
   More code and risk for the same result for the owner.
3. A separate Basic console app. Far too much for a menu change.

## Plan & billing on Basic (added 2026-12-12)
Only the plan and what is due: plan name, price, trial/paid-until line, amount due and date (setup fee included if unpaid), and a Pay button (or "payment link on WhatsApp" for Custom quotes). No limits table, plan grid, packs or referral card.
