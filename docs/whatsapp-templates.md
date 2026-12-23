# WhatsApp templates to submit in MSG91

Submit each one in MSG91 under **WhatsApp > Templates > Create template**, with exactly this name, category, text and buttons.
The code sends them by these names, so a changed name or a changed order of values stops that message.
A test (`backend/tests/whatsapp`) checks this page against the code.

For every template: language **English (en)**, no header, footer `Sent by Ecommee`. Paste the sample values where MSG91 asks for them.

The link button is **Visit website > Dynamic**, with the address `https://ecommee.online/w/{{1}}` and the sample `https://ecommee.online/w/abc123`.

## ecommee_order_confirmed

- **When:** An order is placed (paid, or cash on delivery when confirmation is off).
- **Category:** Utility
- **Text:**

  > Hi {{1}}, your order {{2}} from {{3}} is confirmed. Total: {{4}}. We'll message you when it ships.

- **Sample values:** 1 = `Asha`; 2 = `ORD-1001`; 3 = `Asha Silks`; 4 = `₹1,250`
- **Buttons:** link button `Track order`

## ecommee_order_shipped

- **When:** The store marks the order shipped.
- **Category:** Utility
- **Text:**

  > Hi {{1}}, your order {{2}} from {{3}} has been shipped. {{4}} Tap below to track it.

- **Sample values:** 1 = `Asha`; 2 = `ORD-1001`; 3 = `Asha Silks`; 4 = `Courier: DTDC, tracking number D123456.`
- **Buttons:** link button `Track order`

## ecommee_order_delivered

- **When:** The order is delivered.
- **Category:** Utility
- **Text:**

  > Hi {{1}}, your order {{2}} from {{3}} has been delivered. Thank you for shopping with us.

- **Sample values:** 1 = `Asha`; 2 = `ORD-1001`; 3 = `Asha Silks`
- **Buttons:** link button `View order`

## ecommee_cod_confirm

- **When:** A cash on delivery order is placed and the store asks shoppers to confirm.
- **Category:** Utility
- **Text:**

  > Hi {{1}}, {{3}} received your cash on delivery order {{2}} for {{4}}. Please tap below to confirm it, so the shop can send it.

- **Sample values:** 1 = `Asha`; 2 = `ORD-1001`; 3 = `Asha Silks`; 4 = `₹1,250`
- **Buttons:** link button `Confirm order`

## ecommee_cart_reminder

- **When:** An hour after a shopper who agreed to offers leaves a bag.
- **Category:** Marketing
- **Text:**

  > Hi {{1}}, you left something in your bag at {{2}}. Your items are still there. Tap below to finish your order.

- **Sample values:** 1 = `Asha`; 2 = `Asha Silks`
- **Buttons:** link button `Open my bag`, quick reply `Stop offers`

## ecommee_store_offer

- **When:** A store sends an offer to shoppers who agreed.
- **Category:** Marketing
- **Text:**

  > Hi {{1}}, a message from {{2}}: {{3}} Tap Stop offers if you don't want these messages.

- **Sample values:** 1 = `Asha`; 2 = `Asha Silks`; 3 = `All cotton sarees are 20% off until Sunday.`
- **Buttons:** link button `Visit store`, quick reply `Stop offers`

## ecommee_daily_summary

- **When:** To the store's owner, after 8 pm.
- **Category:** Utility
- **Text:**

  > {{1}}: your summary for {{2}}. Orders: {{3}}. Sales: {{4}}. Low stock: {{5}}. Open your dashboard for the details.

- **Sample values:** 1 = `Asha Silks`; 2 = `23 December`; 3 = `12`; 4 = `₹14,500`; 5 = `3 products`
- **Buttons:** link button `Open dashboard`

## ecommee_domain_expiry

- **When:** To the store's owner, 30, 7, 1 and 0 days before their domain runs out.
- **Category:** Utility
- **Text:**

  > {{1}}. {{2}} This is a reminder from Ecommee about your store's web address.

- **Sample values:** 1 = `ashasilks.in expires in 7 days`; 2 = `Renew it with the company you bought it from.`
- **Buttons:** none

## After they are approved

1. In Railway, on the api and scheduler services, set `MSG91_WHATSAPP_NUMBER` (digits only, with 91), `MSG91_WHATSAPP_NAMESPACE` (shown on an approved template) and `WHATSAPP_PROVIDER=msg91`. `MSG91_AUTH_KEY` is the key sign-in codes already use.
2. Make up a long random `MSG91_WEBHOOK_KEY` and set it on the api service. In MSG91, add a WhatsApp webhook to `https://<api address>/api/v1/whatsapp/webhook` for delivery reports and incoming messages, with the custom header `x-ecommee-key` set to the same value.
3. Send one message to the team's own phone: `python -m app.commands.whatsapp_test +91XXXXXXXXXX`. MSG91's page for the sending request could not be read when this was written, so **check that this message arrives before switching anything on**.
4. Set `FEATURE_WHATSAPP_API=true`. Every store still starts with all messages off.
