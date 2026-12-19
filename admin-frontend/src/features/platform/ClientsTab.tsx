import { useState } from "react";
import { listPlanFeatures } from "../../api/billing";
import {
  clientChangeRequests,
  listClients,
  listSalespeople,
  pauseClient,
  saveClientRazorpay,
  saveOverrides,
  unpauseClient,
  updateChangeRequest,
  updateSetup,
} from "../../api/clients";
import type { Client, Salesperson, SetupUpdate } from "../../api/clients";
import type { Stage } from "../../api/lifecycle";
import Modal from "../../components/common/Modal";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

const STAGES: { key: Stage; label: string }[] = [
  { key: "REGISTERED", label: "Registered" },
  { key: "SETUP_FEE_PAID", label: "Setup fee paid" },
  { key: "IN_SETUP", label: "In setup" },
  { key: "REVIEW", label: "Review" },
  { key: "FIRST_PAYMENT", label: "First payment" },
  { key: "LIVE", label: "Live" },
];
const day = (iso: string | null) => (iso ? new Date(iso.length === 10 ? `${iso}T00:00:00` : iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—");
const rupees = (paise: number | null) => (paise === null ? "" : `₹${(paise / 100).toLocaleString("en-IN")}`);
const paise = (text: string) => Math.round(Number(text || "0") * 100);

/** Every client store: plan, stage, deadline, revisions, next payment, paused, Razorpay, salesperson. */
export default function ClientsTab() {
  const clients = useApi(() => listClients(), []);
  const people = useApi(() => listSalespeople(), []);
  const [open, setOpen] = useState<Client | null>(null);
  const [filter, setFilter] = useState("");
  if (clients.error) return <div className="status status-error" role="alert">{clients.error}</div>;
  if (!clients.data) return <div className="state">Loading…</div>;
  const rows = clients.data.filter((c) => !filter || `${c.name} ${c.subdomain ?? ""}`.toLowerCase().includes(filter.toLowerCase()));
  return (
    <section aria-label="Clients" className="platform-clients">
      <input className="platform-search" placeholder="Search clients" value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Search clients" />
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th scope="col">Client</th><th scope="col">Plan</th><th scope="col">Stage</th><th scope="col">Setup deadline</th>
              <th scope="col">Revisions</th><th scope="col">Next payment</th><th scope="col">Store</th><th scope="col">Razorpay</th>
              <th scope="col">Brought by</th><th scope="col" aria-label="Open items" />
            </tr>
          </thead>
          <tbody>
            {rows.map((c) => (
              <tr key={c.tenant_id}>
                <td><button type="button" className="link" onClick={() => setOpen(c)}>{c.name}</button><div className="muted">{c.subdomain}</div></td>
                <td>{c.plan_name ?? "—"}{c.billing_exempt ? " · exempt" : ""}{c.billing_provider === "manual" || c.billing_provider === "offline" ? " · manual" : ""}</td>
                <td>{c.setup.stage_label}</td>
                <td>{c.setup.stage === "IN_SETUP" ? day(c.setup.setup_deadline) : "—"}</td>
                <td>{c.setup.revisions_used} / {c.setup.free_revisions}</td>
                <td>{c.billing_exempt ? "Exempt" : c.in_setup ? "After review" : day(c.next_payment_at)}</td>
                <td>{c.paused ? <strong className="text-danger">Paused</strong> : c.published ? "Active" : "Not public"}</td>
                <td>{c.razorpay_connected ? "Connected" : "—"}</td>
                <td>{c.salesperson ?? "—"}</td>
                <td>{c.open_notifications > 0 ? `${c.open_notifications} open` : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {open && (
        <ClientDialog
          client={open}
          people={people.data ?? []}
          onClose={() => setOpen(null)}
          onSaved={(next) => {
            setOpen(next);
            clients.reload();
          }}
        />
      )}
    </section>
  );
}

function ClientDialog({ client, people, onClose, onSaved }: { client: Client; people: Salesperson[]; onClose: () => void; onSaved: (c: Client) => void }) {
  const action = useAction();
  const features = useApi(() => listPlanFeatures(), []);
  const changes = useApi(() => clientChangeRequests(client.tenant_id), [client.tenant_id]);
  const [form, setForm] = useState({
    stage: client.setup.stage,
    deadline: client.setup.setup_deadline ?? "",
    free: String(client.setup.free_revisions),
    used: String(client.setup.revisions_used),
    build: client.setup.build_price === null ? "" : String(client.setup.build_price / 100),
    salesperson: client.salesperson_id ?? "",
    commission: client.commission_amount === null ? "" : String(client.commission_amount / 100),
  });
  const [reason, setReason] = useState("");
  const [overrides, setOverrides] = useState<Record<string, boolean>>(client.feature_overrides);
  const [exempt, setExempt] = useState(client.billing_exempt);
  const [keys, setKeys] = useState({ key_id: "", key_secret: "", webhook_secret: "" });

  const save = async () => {
    const body: SetupUpdate = {
      stage: form.stage,
      free_revisions: Number(form.free),
      revisions_used: Number(form.used),
      ...(form.deadline ? { setup_deadline: form.deadline } : {}),
      ...(form.build ? { build_price: paise(form.build) } : {}),
      ...(form.salesperson ? { salesperson_id: form.salesperson } : { clear_salesperson: true }),
      ...(form.commission ? { commission_amount: paise(form.commission) } : { clear_commission: true }),
    };
    const saved = await action.run(() => updateSetup(client.tenant_id, body), "Saved.", "Could not save");
    if (saved?.data) onSaved(saved.data);
  };
  const extras = (features.data ?? []).filter((f) => f.group === "extra");
  const storefrontSwitches = ["whatsapp_order_button", "powered_by_footer"];

  return (
    <Modal title={client.name} onClose={onClose} wide>
      <StatusMessage status={action.status} />
      <h4>Setup</h4>
      <div className="platform-plan-grid">
        <label>Stage
          <select value={form.stage} onChange={(e) => setForm({ ...form, stage: e.target.value as Stage })}>
            {STAGES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
        </label>
        <label>Setup deadline<input type="date" value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} /></label>
        <label>Free revisions<input inputMode="numeric" value={form.free} onChange={(e) => setForm({ ...form, free: e.target.value })} /></label>
        <label>Revisions used<input inputMode="numeric" value={form.used} onChange={(e) => setForm({ ...form, used: e.target.value })} /></label>
        <label>Build price (₹, Custom)<input inputMode="decimal" value={form.build} onChange={(e) => setForm({ ...form, build: e.target.value })} /></label>
        <label>Brought by
          <select value={form.salesperson} onChange={(e) => setForm({ ...form, salesperson: e.target.value })}>
            <option value="">Nobody</option>
            {people.filter((p) => p.is_active || p.id === form.salesperson).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
        <label>Commission per payment (₹, empty = default)<input inputMode="decimal" value={form.commission} onChange={(e) => setForm({ ...form, commission: e.target.value })} /></label>
      </div>
      <button className="primary" disabled={action.busy} onClick={save}>Save setup</button>

      <h4>Pause</h4>
      {client.billing_exempt ? (
        <p className="muted">Exempt: this store is never paused.</p>
      ) : client.paused_by_team ? (
        <p>
          Paused{client.paused_reason ? `: ${client.paused_reason}` : ""}.{" "}
          <button className="btn" disabled={action.busy} onClick={async () => {
            const done = await action.run(() => unpauseClient(client.tenant_id), "Store unpaused.", "Could not unpause");
            if (done?.data) onSaved(done.data);
          }}>Unpause</button>
        </p>
      ) : (
        <form className="form" onSubmit={async (e) => {
          e.preventDefault();
          const done = await action.run(() => pauseClient(client.tenant_id, reason.trim()), "Store paused. Shoppers see 'temporarily unavailable'.", "Could not pause");
          if (done?.data) onSaved(done.data);
        }}>
          <label>Reason (shown to the team)<input value={reason} onChange={(e) => setReason(e.target.value)} required maxLength={300} placeholder="December payment missed" /></label>
          <button className="btn" disabled={action.busy}>Pause storefront</button>
          <p className="muted">Only the storefront closes. The client&apos;s dashboard keeps working and shows how to pay.</p>
        </form>
      )}

      <h4>Exemption and switches</h4>
      <label className="checkbox"><input type="checkbox" checked={exempt} onChange={(e) => setExempt(e.target.checked)} /> Exempt from billing, limits and pausing (demo store)</label>
      <p className="muted">Extras are for Custom clients. A switch left unset follows the plan.</p>
      <div className="platform-plan-features">
        {[...extras.map((f) => ({ key: f.key, label: f.label })), ...storefrontSwitches.map((k) => ({ key: k, label: k === "whatsapp_order_button" ? "Order on WhatsApp button" : "“Powered by Ecommee” footer" }))].map((f) => (
          <label key={f.key} className="checkbox">
            <select
              value={f.key in overrides ? (overrides[f.key] ? "on" : "off") : "plan"}
              onChange={(e) => {
                const next = { ...overrides };
                if (e.target.value === "plan") delete next[f.key];
                else next[f.key] = e.target.value === "on";
                setOverrides(next);
              }}
              aria-label={f.label}
            >
              <option value="plan">Plan</option><option value="on">On</option><option value="off">Off</option>
            </select>{" "}
            {f.label}
          </label>
        ))}
      </div>
      <button className="btn" disabled={action.busy} onClick={async () => {
        const done = await action.run(() => saveOverrides(client.tenant_id, { billing_exempt: exempt, feature_overrides: overrides }), "Saved.", "Could not save");
        if (done?.data) onSaved(done.data);
      }}>Save switches</button>

      <h4>Razorpay {client.razorpay_connected ? "(connected)" : ""}</h4>
      <form className="form" onSubmit={async (e) => {
        e.preventDefault();
        const done = await action.run(
          () => saveClientRazorpay(client.tenant_id, { key_id: keys.key_id.trim(), key_secret: keys.key_secret || null, webhook_secret: keys.webhook_secret || null, is_enabled: true }),
          null,
          "Could not connect Razorpay",
        );
        if (done?.data) {
          setKeys({ key_id: "", key_secret: "", webhook_secret: "" });
          action.setStatus({ type: "success", text: `Razorpay connected. Webhook URL for the client's Razorpay dashboard: ${done.data.webhook_url}` });
        }
      }}>
        <div className="platform-plan-grid">
          <label>Key Id<input value={keys.key_id} onChange={(e) => setKeys({ ...keys, key_id: e.target.value })} required placeholder="rzp_live_…" autoComplete="off" /></label>
          <label>Key Secret<input type="password" value={keys.key_secret} onChange={(e) => setKeys({ ...keys, key_secret: e.target.value })} autoComplete="new-password" /></label>
          <label>Webhook secret<input type="password" value={keys.webhook_secret} onChange={(e) => setKeys({ ...keys, webhook_secret: e.target.value })} autoComplete="new-password" /></label>
        </div>
        <button className="btn" disabled={action.busy}>{client.razorpay_connected ? "Replace keys" : "Connect Razorpay"}</button>
        <p className="muted">Keys are checked with Razorpay, stored encrypted and never shown again.</p>
      </form>

      <h4>Change requests</h4>
      {changes.data && changes.data.length === 0 && <p className="muted">None.</p>}
      {changes.data && changes.data.length > 0 && (
        <ul className="platform-changes">
          {changes.data.map((c) => (
            <li key={c.id}>
              <span>{c.description}</span>{" "}
              <span className="muted">{c.charged ? `charged${c.quote_amount !== null ? ` ${rupees(c.quote_amount)}` : ", needs a quote"}` : "free revision"} · {c.status}</span>{" "}
              {c.status === "OPEN" && (
                <>
                  {c.charged && (
                    <QuoteInput onSave={async (amount) => {
                      await action.run(() => updateChangeRequest(c.id, { quote_amount: paise(amount) }), "Quote saved.", "Could not save");
                      changes.reload();
                    }} />
                  )}{" "}
                  <button type="button" className="link" onClick={async () => {
                    await action.run(() => updateChangeRequest(c.id, { status: "DONE" }), "Marked done.", "Could not save");
                    changes.reload();
                  }}>Done</button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </Modal>
  );
}

function QuoteInput({ onSave }: { onSave: (rupeeText: string) => void }) {
  const [amount, setAmount] = useState("");
  return (
    <span className="platform-quote">
      <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="Quote ₹" aria-label="Quote in rupees" size={8} />
      <button type="button" className="link" disabled={!amount} onClick={() => onSave(amount)}>Set quote</button>
    </span>
  );
}
