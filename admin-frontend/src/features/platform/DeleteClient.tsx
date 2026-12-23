import { useState } from "react";
import type { FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { clientRemoval, closeClient, deleteClient } from "../../api/clients";
import type { Client } from "../../api/clients";
import { reinstateBrand } from "../../api/platform";
import ConfirmButton from "../../components/common/ConfirmButton";
import Modal from "../../components/common/Modal";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { day } from "./ClientsTab";

/** The last panel of a client's page: delete the client, or reopen one that was closed. */
export default function DeleteClient({ client: c, onChanged }: { client: Client; onChanged: () => void }) {
  const [asking, setAsking] = useState(false);
  const action = useAction();
  if (c.billing_exempt) return null; // the demo store
  return (
    <section className="panel sa-delete" aria-labelledby="sa-delete">
      <h2 id="sa-delete">{c.closed_at ? "This client is closed" : "Delete client"}</h2>
      {c.closed_at ? (
        <>
          <p className="muted">Closed on {day(c.closed_at)}. The shop and dashboard are shut. Payments, invoices and orders are kept.</p>
          <div>
            <ConfirmButton disabled={action.busy} confirmLabel="Reopen" message={`Reopen ${c.name}? The shop and dashboard work again. If the plan has run out, the shop stays paused until they pay. They set up automatic payment again themselves.`}
              onConfirm={async () => { if (await action.run(() => reinstateBrand(c.tenant_id), `${c.name} is open again.`, "Could not reopen")) onChanged(); }}>
              Reopen client
            </ConfirmButton>
          </div>
        </>
      ) : (
        <>
          <p className="muted">A client who never paid or sold anything is deleted for good. Anyone else is closed, and their payments and orders are kept.</p>
          <div><button type="button" className="danger" onClick={() => setAsking(true)}>Delete client</button></div>
        </>
      )}
      <StatusMessage status={action.status} />
      {asking && <DeleteDialog client={c} onClose={() => setAsking(false)} onClosed={() => { setAsking(false); onChanged(); }} />}
    </section>
  );
}

function DeleteDialog({ client: c, onClose, onClosed }: { client: Client; onClose: () => void; onClosed: () => void }) {
  const check = useApi(() => clientRemoval(c.tenant_id), [c.tenant_id]);
  const [typed, setTyped] = useState("");
  const action = useAction();
  const navigate = useNavigate();
  const plan = check.data;
  const forGood = plan?.action === "delete";
  const tidy = (text: string) => text.trim().replace(/\s+/g, " ").toLowerCase();
  const matches = tidy(typed) === tidy(c.name);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!plan || !matches) return;
    if (forGood) {
      if (await action.run(() => deleteClient(c.tenant_id, typed), null, "Could not delete")) navigate("/clients", { state: { deleted: c.name } });
    } else if (await action.run(() => closeClient(c.tenant_id, typed), null, "Could not close")) onClosed();
  }

  return (
    <Modal title={plan?.action === "close" ? `Close ${c.name}` : `Delete ${c.name}`} onClose={onClose}>
      {check.error && <div className="status status-error" role="alert">{check.error}</div>}
      {!plan && !check.error && <div className="state">Checking this client…</div>}
      {plan?.action === "refused" && <p>{plan.reason}</p>}
      {plan && plan.action !== "refused" && (
        <form className="form" onSubmit={submit}>
          {forGood ? (
            <p><strong>This can&apos;t be undone.</strong> The store, its products and photos, and its owner&apos;s login are deleted for good. Its web address becomes free. A login used for another store is kept.</p>
          ) : (
            <p>This client has {plan.keeps.join(" and ")}, so those records are kept. The shop and dashboard shut now, automatic payments stop, and we send them no more emails. You can reopen the client later.</p>
          )}
          <label className="field">
            <span className="field-label">Type <strong>{c.name}</strong> to confirm</span>
            <input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" autoCapitalize="off" spellCheck={false} />
          </label>
          <StatusMessage status={action.status} />
          <div className="platform-dialog-actions">
            <button type="button" onClick={onClose}>Cancel</button>
            <button className="danger" disabled={!matches || action.busy}>{action.busy ? "Please wait…" : forGood ? "Delete for good" : "Close client"}</button>
          </div>
        </form>
      )}
    </Modal>
  );
}
