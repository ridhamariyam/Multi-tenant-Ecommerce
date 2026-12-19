# Store sign-up and review on ecommee.online (replaces the Tally form)

Approved in chat 2026-12-12 ("yes...do it").

## Why
Clients sign up and pay on ecommee.online instead of a Tally form plus WhatsApp screenshots. The platform
team still checks and builds every store before shoppers see it (the setup fee is a done-for-you setup).

## What the client gets
`ecommee.online/admin/start` — "Start your store", six short steps with a progress bar. Each step saves, so a
client who leaves can sign in later and carry on where they stopped.

1. **You** — name, WhatsApp number, email, password (creates the merchant account).
2. **Your shop** — store name, web address (subdomain), town, Instagram link (creates the brand, unpublished).
3. **Look** — logo (required), brand colour, tagline, about text (required).
4. **Products** — the categories they sell (required, one per line) and at least 3 products, each with a photo,
   name and price (required); at most 5 on Basic, 15 on Pro (what the setup fee covers).
5. **Delivery & payments** — where they deliver, delivery charge, delivery time, COD yes/no, returns policy,
   shop address, support WhatsApp, Razorpay account ready yes/no.
6. **Plan & pay** — Basic or Pro, monthly or yearly, the amount (first payment + one-time setup), then Razorpay.
   If online billing is not set up on the server, the step says the team will send a payment link on
   WhatsApp and the client can still submit.

After submitting: a success page — "Your brand is registered. It is in review and we are making your store
live. Please wait, we'll message you on WhatsApp. Come back later." Signing in shows the same page until the
store is made live (the console stays closed during review). If the team asks for changes, signing in shows
the team's note and reopens the steps.

## What the platform team gets
A new **Applications** tab, first in the Platform console, with numbers on top (waiting for review, live in
the last 7 days, plan money received this month) and a list of sign-ups (draft, submitted, changes asked,
live) with paid / not paid. Opening one shows every answer, the logo and product photos, and the payment.
Buttons:
- **Set up store** — fills the store from the answers: colours, logo, tagline, address, WhatsApp, social
  link, categories, the products (with photos), delivery charge and time, COD on/off, About / Shipping /
  Returns pages. Can be run again; it never duplicates.
- **Make live** — publishes the store, marks the application live, emails the owner.
- **Ask for changes** — a note to the client; status "changes asked"; emails the owner.

## Rules
- Only brands that signed up through `/start` are held for review; existing brands are unaffected.
- `/register` and the website's sign-up buttons lead to `/start`.
- Paying online at sign-up charges now (no trial delay): the brand becomes ACTIVE on its plan.
- Required answers are checked again by the server on submit; a missing one names the step.
- Prices come from the plans (Basic ₹699 + ₹500 setup, Pro ₹1,699 + ₹999 setup today).

## Approaches considered
- **Wizard in the console app under /admin/start (chosen):** reuses sign-in, brand tokens, image upload and
  Razorpay checkout already in the console; still on ecommee.online.
- Wizard in the website (Next.js): would duplicate auth, uploads and checkout in a second app.
- Keep Tally and import submissions: keeps the double work the client wants gone.

## Builder's calls (mine, open to change)
Minimum of 3 products; owner is emailed (WhatsApp sending is not built); answers kept as one JSON document
per application; product photos use the existing upload endpoint.
