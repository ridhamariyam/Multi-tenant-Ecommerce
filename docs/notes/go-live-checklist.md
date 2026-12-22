# Team go-live checklist

For the Ecommee team, when a client's store goes live.

## Every store
- The client has reviewed the store through the review link.
- The first month is paid and recorded in the console (Clients → the store → Payments).
- The store is published, and the public address opens.

## Pro stores, in addition
- Custom domain: the DNS check passes and the team has approved the domain.
- Ads tracking: the client's Meta Pixel and Google Analytics IDs are saved, and they
  appear in the store's page source.
- **Google sign-in** (only once Google login is set up on production):
  1. Open Google Cloud Console → APIs & Services → Credentials → the Ecommee web client.
  2. Under **Authorised JavaScript origins**, add the store's exact address:
     `https://<subdomain>.ecommee.online`, and for a custom domain both
     `https://theirshop.com` and `https://www.theirshop.com`.
     Google does not accept wildcards, and redirect URIs are not needed (the sign-in
     uses Google's popup).
  3. Save. It can take a few minutes to work, then test "Continue with Google" on the
     store.

Later: one central sign-in page (for example on ecommee.online) would remove the
per-store Google step. Not built yet.

## Moving a Basic store to Pro (until self-upgrade is switched on)
Merchants can't upgrade themselves for now (`MERCHANT_SELF_UPGRADE` is off). They see
"Want Pro? Message us on WhatsApp". The team records the Pro payment in the console.
The amount is (Pro − Basic) × days left ÷ days in the period (no setup charge:
both plans' setup fee is ₹500), with tax as for any plan payment. Work it out by hand for now.

Known gap until the next update: switching the plan in the console (or recording a Pro
payment) starts a fresh full period from the switch day. It does not keep the old
renewal date. Note the old renewal date before switching. The next update keeps it
automatically.
