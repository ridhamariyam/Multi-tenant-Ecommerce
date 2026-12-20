import { useState } from "react";
import { disconnectPaymentGateway, getPaymentGateway, savePaymentGateway, startRazorpayConnect } from "../../api/payments";
import type { PaymentGateway } from "../../api/payments";
import ConfirmButton from "../../components/common/ConfirmButton";
import Field from "../../components/common/Field";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import RazorpayHelp from "../lifecycle/RazorpayHelp";
import SupportWhatsApp from "../../components/common/SupportWhatsApp";

/**
 * Online payments go straight to the brand's own Razorpay account. The key
 * secret and webhook secret are sent once, checked with Razorpay, stored
 * encrypted and never shown again.
 */
export default function PaymentGatewayPanel({ canEdit }: { canEdit: boolean }) {
  const gw = useApi(getPaymentGateway, []);
  if (gw.error) return <div className="status status-error" role="alert">{gw.error}</div>;
  if (!gw.data) return <div className="state">Loading payments…</div>;
  // Until Razorpay approves "Connect with Razorpay", merchants don't type API keys:
  // the Ecommee team connects the account. Keys already saved keep working.
  if (gw.data.source !== "platform" && gw.data.merchant_keys === false) return <TeamConnected gateway={gw.data} canEdit={canEdit} />;
  if (gw.data.source === "none") return <SelfConnect initial={gw.data} canEdit={canEdit} />;
  return <GatewayForm initial={gw.data} canEdit={canEdit} />;
}

const RAZORPAY_SIGNUP = "https://dashboard.razorpay.com/signup";
const RAZORPAY_API_KEYS = "https://dashboard.razorpay.com/app/website-app-settings/api-keys";
const RAZORPAY_WEBHOOKS = "https://dashboard.razorpay.com/app/webhooks";

/**
 * Not connected yet: two plain choices. "Connect Razorpay" opens the steps and the key boxes;
 * "Help me set it up" asks the Ecommee team (request + WhatsApp).
 */
function SelfConnect({ initial, canEdit }: { initial: PaymentGateway; canEdit: boolean }) {
  const [open, setOpen] = useState<"connect" | "help" | null>(null);
  if (open === "connect") return <GatewayForm initial={initial} canEdit={canEdit} onBack={() => setOpen(null)} />;
  return (
    <section className="panel order-sheet-panel razorpay-connect" aria-labelledby="payment-gateway-title">
      <h3 id="payment-gateway-title">Get paid online with Razorpay</h3>
      <p>Shoppers pay by UPI, card or net banking, and the money goes straight to your own Razorpay account. Until you connect, shoppers can pay cash on delivery.</p>
      <div className="razorpay-connect-actions">
        {canEdit && <button type="button" className="primary" onClick={() => setOpen("connect")}>Connect Razorpay</button>}
        <button type="button" aria-expanded={open === "help"} onClick={() => setOpen(open === "help" ? null : "help")}>Help me set it up</button>
      </div>
      <p className="muted razorpay-connect-note">No Razorpay account yet? <a href={RAZORPAY_SIGNUP} target="_blank" rel="noreferrer">Sign up free on Razorpay ↗</a>. It takes a day or two for Razorpay to approve it.</p>
      {open === "help" && <RazorpayHelp connected={false} selfConnect />}
    </section>
  );
}

function TeamConnected({ gateway, canEdit }: { gateway: PaymentGateway; canEdit: boolean }) {
  const action = useAction();
  const connected = gateway.source === "own" && gateway.connected;
  return (
    <section className="panel order-sheet-panel" aria-labelledby="payment-gateway-title">
      <h3 id="payment-gateway-title">Online payments — Razorpay</h3>
      {connected && (
        <p className="muted">
          Connected: <code>{gateway.key_id}</code> ({gateway.mode === "live" ? "live — real payments" : "test mode"}). Customers pay straight into your Razorpay account.
        </p>
      )}
      {gateway.oauth && !connected && canEdit && (
        <>
          <StatusMessage status={action.status} />
          <button
            className="primary"
            disabled={action.busy}
            onClick={async () => {
              const started = await action.run(() => startRazorpayConnect(), null, "Could not start Connect with Razorpay");
              if (started?.data) window.location.assign(started.data.authorize_url);
            }}
          >
            Connect with Razorpay
          </button>
        </>
      )}
      <RazorpayHelp connected={connected} />
    </section>
  );
}

function GatewayForm({ initial, canEdit, onBack }: { initial: PaymentGateway; canEdit: boolean; onBack?: () => void }) {
  const [current, setCurrent] = useState(initial);
  const [keyId, setKeyId] = useState(initial.source === "own" ? initial.key_id ?? "" : "");
  const [keySecret, setKeySecret] = useState("");
  const [webhookSecret, setWebhookSecret] = useState("");
  const action = useAction();
  const own = current.source === "own";
  // Connected: just the status, with the steps and key boxes behind "Change Razorpay keys".
  const [editing, setEditing] = useState(!(initial.source === "own" && initial.connected));

  return (
    <section className="panel order-sheet-panel" aria-labelledby="payment-gateway-title">
      <h3 id="payment-gateway-title">Online payments — Razorpay</h3>
      {current.source === "platform" ? (
        <div className="notice" role="status">
          This store uses the platform&apos;s Razorpay account{current.key_id ? <> (<code>{current.key_id}</code>, {current.mode})</> : " — not configured on the server yet"}.
        </div>
      ) : (
        <p className="muted">
          {own && current.connected
            ? <>Connected: <code>{current.key_id}</code> ({current.mode === "live" ? "live — real payments" : "test mode"}). Customers pay straight into your Razorpay account.</>
            : "Connect your Razorpay account to accept UPI, cards and net banking. Until then customers can only pay cash on delivery."}
        </p>
      )}

      <StatusMessage status={action.status} />
      {current.source !== "platform" && !editing && canEdit && (
        <div className="razorpay-connect-actions">
          <button type="button" onClick={() => setEditing(true)}>Change Razorpay keys</button>
          <SupportWhatsApp message="Hi Ecommee, I need help with Razorpay for my store." label="Help on WhatsApp" />
        </div>
      )}
      {current.source !== "platform" && editing && (
        <>
          <ol className="order-sheet-steps">
            <li>Open <a href={RAZORPAY_API_KEYS} target="_blank" rel="noreferrer">API Keys in your Razorpay dashboard ↗</a> and tap <strong>Generate key</strong>. Copy the Key Id and Key Secret.</li>
            <li>
              Open <a href={RAZORPAY_WEBHOOKS} target="_blank" rel="noreferrer">Webhooks ↗</a> → <strong>Add new webhook</strong>. Paste this address:{" "}
              <code className="order-sheet-email">{current.webhook_url}</code>{" "}
              <button type="button" className="link" onClick={() => void navigator.clipboard?.writeText(current.webhook_url)}>Copy</button>,
              type any secret word, and tick <em>payment.captured</em>, <em>order.paid</em>, <em>refund.processed</em> and <em>refund.failed</em>.
            </li>
            <li>Paste the two keys and your secret word below and tap <strong>Connect Razorpay</strong>. We check them with Razorpay first.</li>
          </ol>

          <form
            className="form"
            onSubmit={async (e) => {
              e.preventDefault();
              const saved = await action.run(
                () => savePaymentGateway({ key_id: keyId.trim(), key_secret: keySecret || null, webhook_secret: webhookSecret || null, is_enabled: true }),
                "Razorpay connected. Customers can now pay online.",
                "Could not connect Razorpay",
              );
              if (saved?.data) {
                setCurrent(saved.data);
                setEditing(false);
                setKeySecret("");
                setWebhookSecret("");
              }
            }}
          >
            <fieldset className="form" disabled={!canEdit || action.busy} style={{ border: 0, padding: 0 }}>
              <div className="form-grid">
                <Field label="Key Id" hint="Starts with rzp_live_ (real payments) or rzp_test_ (testing).">
                  <input value={keyId} onChange={(e) => setKeyId(e.target.value)} placeholder="rzp_live_…" maxLength={64} required autoComplete="off" />
                </Field>
                <Field label="Key Secret" hint={own ? "Leave empty to keep the saved secret." : undefined}>
                  <input type="password" value={keySecret} onChange={(e) => setKeySecret(e.target.value)} maxLength={200} required={!own} autoComplete="new-password" />
                </Field>
                <Field label="Webhook secret word" hint={current.has_webhook_secret ? "Saved. Leave empty to keep it." : "The secret word from step 2. It confirms payments even if the shopper closes the page."}>
                  <input type="password" value={webhookSecret} onChange={(e) => setWebhookSecret(e.target.value)} maxLength={200} autoComplete="new-password" />
                </Field>
              </div>
              {canEdit && (
                <div className="order-sheet-actions">
                  <button className="primary" disabled={action.busy}>{own ? "Update" : "Connect Razorpay"}</button>
                  {!own && onBack && <button type="button" onClick={onBack} disabled={action.busy}>Back</button>}
                  {own && (
                    <ConfirmButton
                      message="Customers will only be able to pay cash on delivery until you connect Razorpay again."
                      confirmLabel="Disconnect"
                      title="Turn off online payments?"
                      onConfirm={async () => {
                        const result = await action.run(() => disconnectPaymentGateway(), "Disconnected. Only cash on delivery is offered now.", "Could not disconnect");
                        if (result?.data) {
                          setCurrent(result.data);
                          setKeyId("");
                        }
                      }}
                    >
                      Disconnect
                    </ConfirmButton>
                  )}
                </div>
              )}
            </fieldset>
          </form>
          {own && !current.has_webhook_secret && (
            <div className="status status-warn" role="status">Add the webhook secret so payments are confirmed even when a customer closes the page before returning.</div>
          )}
        </>
      )}
    </section>
  );
}
