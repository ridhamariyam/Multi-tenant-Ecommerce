import { useState } from "react";
import { deleteCourierAccount, getCourierAccount, saveCourierAccount } from "../../api/shipments";
import type { CourierAccount } from "../../api/shipments";
import ConfirmButton from "../../components/common/ConfirmButton";
import Field from "../../components/common/Field";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

/**
 * The brand's own Shiprocket API user. The password is checked with
 * Shiprocket, stored encrypted and never shown again; the webhook token is
 * this brand's own (it only updates this brand's parcels).
 */
export default function CourierAccountPanel({ canEdit }: { canEdit: boolean }) {
  const account = useApi(getCourierAccount, []);
  if (account.error) return <div className="status status-error" role="alert">{account.error}</div>;
  if (!account.data) return <div className="state">Loading Shiprocket account…</div>;
  return <AccountForm initial={account.data} canEdit={canEdit} />;
}

function AccountForm({ initial, canEdit }: { initial: CourierAccount; canEdit: boolean }) {
  const [current, setCurrent] = useState(initial);
  const [email, setEmail] = useState(initial.api_email ?? "");
  const [password, setPassword] = useState("");
  const action = useAction();

  return (
    <section className="panel order-sheet-panel" aria-labelledby="courier-account-title">
      <h3 id="courier-account-title">Shiprocket account</h3>
      <p className="muted">
        {current.connected
          ? <>Connected as <code>{current.api_email}</code>. Couriers are booked and tracked on your own Shiprocket account.</>
          : current.uses_platform_account
            ? "This store uses the platform's Shiprocket account. Connect your own below to book on your account instead."
            : "Connect your Shiprocket account to compare courier rates, book pickups, print labels and track parcels."}
      </p>
      <ol className="order-sheet-steps">
        <li>In Shiprocket open <strong>Settings → API → Configure</strong> and create an API user (a separate email, not your panel login). Copy its email and password.</li>
        <li>Paste them below and save. We check the login with Shiprocket first.</li>
        {current.connected && current.webhook_url && (
          <li>
            In <strong>Settings → API → Webhooks</strong>, set the URL to <code className="order-sheet-email">{current.webhook_url}</code> and the token
            (sent as <code>x-api-key</code>) to <code className="order-sheet-email">{current.webhook_token}</code>, so parcel updates arrive straight away.
          </li>
        )}
      </ol>
      <StatusMessage status={action.status} />
      <form
        className="form"
        onSubmit={async (e) => {
          e.preventDefault();
          const saved = await action.run(
            () => saveCourierAccount({ api_email: email.trim(), api_password: password || null }),
            "Shiprocket connected.",
            "Could not connect Shiprocket",
          );
          if (saved?.data) {
            setCurrent(saved.data);
            setPassword("");
          }
        }}
      >
        <fieldset className="form" disabled={!canEdit || action.busy} style={{ border: 0, padding: 0 }}>
          <div className="form-grid">
            <Field label="API user email">
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} maxLength={255} required autoComplete="off" />
            </Field>
            <Field label="API user password" hint={current.connected ? "Leave empty to keep the saved password." : undefined}>
              <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} maxLength={200} required={!current.connected} autoComplete="new-password" />
            </Field>
          </div>
          {canEdit && (
            <div className="order-sheet-actions">
              <button className="primary" disabled={action.busy}>{current.connected ? "Update" : "Connect Shiprocket"}</button>
              {current.connected && (
                <ConfirmButton
                  title="Disconnect Shiprocket?"
                  confirmLabel="Disconnect"
                  message="You won't be able to book couriers or get tracking updates until you connect again. Existing shipments are kept."
                  onConfirm={async () => {
                    const r = await action.run(() => deleteCourierAccount(), "Shiprocket disconnected.", "Could not disconnect");
                    if (r?.data) {
                      setCurrent(r.data);
                      setEmail("");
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
    </section>
  );
}
