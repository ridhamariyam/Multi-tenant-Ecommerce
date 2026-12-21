import { useState } from "react";
import { getPlatformSettings, savePlatformSettings } from "../../api/billing";
import {
  addSalesperson, assignSalesClient, commissionReport, deleteSalesperson, editSalesperson, getSalesperson, listClients, listSalespeople,
  salespersonLogin, unassignSalesClient,
} from "../../api/clients";
import type { SalesClient, Salesperson, SalespersonInput } from "../../api/clients";
import ConfirmButton from "../../components/common/ConfirmButton";
import SalesOverviewView from "../sales/SalesOverviewView";
import "../sales/sales.css";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN")}`;
const thisMonth = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }).slice(0, 7);

/** Salespeople (each can have a dashboard login) and the commission they're owed each month. */
export default function SalesTab() {
  const people = useApi(() => listSalespeople(), []);
  const [month, setMonth] = useState(thisMonth());
  const report = useApi(() => commissionReport(month), [month]);
  return (
    <section aria-label="Sales" className="platform-sales">
      <DefaultCommission />
      <h3>Salespeople</h3>
      <p className="muted">Give a salesperson a dashboard login and they can see their own clients and commission at app.ecommee.online. Add or remove a salesperson's clients under Clients & commission (or on the client's Setup tab).</p>
      {people.error && <div className="status status-error" role="alert">{people.error}</div>}
      {people.data && people.data.length === 0 && <p className="muted">No salespeople yet.</p>}
      {people.data && people.data.length > 0 && (
        <ul className="sa-people" aria-label="Salespeople">
          {people.data.map((p) => <PersonCard key={`${p.id}-${p.email}-${p.name}-${p.phone}`} person={p} onChanged={people.reload} />)}
        </ul>
      )}
      <AddPerson onAdded={people.reload} />
      <h3>Commission report</h3>
      <label>Month <input type="month" value={month} onChange={(e) => setMonth(e.target.value)} /></label>
      <p className="muted">Every payment from a client in its first 12 months (from its first payment) earns its salesperson a fixed amount.</p>
      {report.error && <div className="status status-error" role="alert">{report.error}</div>}
      {report.data && (
        <>
          <div className="table-wrap">
            <table>
              <thead><tr><th scope="col">Salesperson</th><th scope="col">Payments</th><th scope="col">Owed</th></tr></thead>
              <tbody>
                {report.data.totals.map((t) => <tr key={t.salesperson_id}><td>{t.salesperson}</td><td>{t.payments}</td><td>{rupees(t.total)}</td></tr>)}
                <tr><th scope="row">Total</th><td>{report.data.lines.length}</td><td><strong>{rupees(report.data.total)}</strong></td></tr>
              </tbody>
            </table>
          </div>
          {report.data.lines.length > 0 && (
            <div className="table-wrap">
              <table>
                <thead><tr><th scope="col">Salesperson</th><th scope="col">Client</th><th scope="col">Paid on</th><th scope="col">Receipt</th><th scope="col">Payment</th><th scope="col">Commission</th></tr></thead>
                <tbody>
                  {report.data.lines.map((l) => (
                    <tr key={l.payment_id}>
                      <td>{l.salesperson}</td><td>{l.client}</td><td>{new Date(l.paid_at).toLocaleDateString("en-GB")}</td>
                      <td>{l.receipt_number ?? "—"}</td><td>{rupees(l.payment_amount)}</td><td>{rupees(l.commission)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

function DefaultCommission() {
  const settings = useApi(() => getPlatformSettings(), []);
  const [value, setValue] = useState<string | null>(null);
  const action = useAction();
  if (!settings.data) return null;
  const shown = value ?? String((settings.data.default_commission ?? 15000) / 100);
  return (
    <form className="panel platform-plan-form" onSubmit={async (e) => {
      e.preventDefault();
      await action.run(
        () => savePlatformSettings({ ...settings.data!, default_commission: Math.round(Number(shown || "0") * 100) }),
        "Default commission saved.",
        "Could not save",
      );
      settings.reload();
    }}>
      <StatusMessage status={action.status} />
      <label>Default commission per client payment (₹)<input inputMode="decimal" value={shown} onChange={(e) => setValue(e.target.value)} /></label>
      <p className="muted">A client can have its own amount (set it on the client). This is used for the rest.</p>
      <button className="btn" disabled={action.busy}>Save</button>
    </form>
  );
}

const waLink = (phone: string) => `https://wa.me/${phone.replace(/\D/g, "").replace(/^(\d{10})$/, "91$1")}`;

type Form = Record<"name" | "phone" | "email" | "city" | "address" | "upi_id" | "bank_holder_name" | "bank_account_number" | "bank_ifsc" | "notes" | "commission", string>;

const formOf = (p?: Salesperson): Form => ({
  name: p?.name ?? "", phone: p?.phone ?? "", email: p?.email ?? "", city: p?.city ?? "", address: p?.address ?? "",
  upi_id: p?.upi_id ?? "", bank_holder_name: p?.bank_holder_name ?? "", bank_account_number: p?.bank_account_number ?? "",
  bank_ifsc: p?.bank_ifsc ?? "", notes: p?.notes ?? "", commission: p?.commission_amount != null ? String(p.commission_amount / 100) : "",
});

/** The form as the API wants it: blanks are null, the commission in paise (blank = the platform default). */
function bodyOf(f: Form, is_active: boolean): SalespersonInput | string {
  const text = (v: string) => v.trim() || null;
  let commission_amount: number | null = null;
  if (f.commission.trim()) {
    const rupees = Number(f.commission.trim());
    if (!Number.isFinite(rupees) || rupees < 0) return "Enter the commission in rupees, like 250.";
    commission_amount = Math.round(rupees * 100);
  }
  return {
    name: f.name.trim(), phone: text(f.phone), email: text(f.email), is_active, city: text(f.city), address: text(f.address),
    upi_id: text(f.upi_id), bank_holder_name: text(f.bank_holder_name), bank_account_number: text(f.bank_account_number),
    bank_ifsc: text(f.bank_ifsc), notes: text(f.notes), commission_amount,
  };
}

/** Every detail the team keeps for a salesperson. */
function PersonFields({ form, setForm }: { form: Form; setForm: (f: Form) => void }) {
  const field = (key: keyof Form) => ({ value: form[key], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setForm({ ...form, [key]: e.target.value }) });
  return (
    <>
      <div className="sa-person-fields">
        <label>Name<input {...field("name")} required maxLength={120} /></label>
        <label>Phone<input {...field("phone")} inputMode="tel" maxLength={20} /></label>
        <label>Email (for their dashboard login)<input type="email" {...field("email")} maxLength={255} /></label>
        <label>City<input {...field("city")} maxLength={80} /></label>
        <label>Commission per client payment (₹)<input {...field("commission")} inputMode="decimal" placeholder="Platform default" /></label>
      </div>
      <label className="sa-person-wide">Address<textarea {...field("address")} rows={2} maxLength={1000} /></label>
      <fieldset className="sa-person-fields">
        <legend>Where their commission is paid</legend>
        <label>UPI ID<input {...field("upi_id")} placeholder="name@okbank" maxLength={100} /></label>
        <label>Account holder<input {...field("bank_holder_name")} maxLength={120} /></label>
        <label>Bank account number<input {...field("bank_account_number")} inputMode="numeric" maxLength={30} autoComplete="off" /></label>
        <label>IFSC<input {...field("bank_ifsc")} maxLength={11} placeholder="SBIN0001234" /></label>
      </fieldset>
      <label className="sa-person-wide">Notes (only the team sees these)<textarea {...field("notes")} rows={2} maxLength={2000} /></label>
    </>
  );
}

function AddPerson({ onAdded }: { onAdded: () => void }) {
  const [form, setForm] = useState<Form>(formOf());
  const action = useAction();
  return (
    <form className="panel sa-person-form" aria-label="Add a salesperson" onSubmit={async (e) => {
      e.preventDefault();
      const body = bodyOf(form, true);
      if (typeof body === "string") return void action.setStatus({ type: "error", text: body });
      const done = await action.run(() => addSalesperson(body), "Added. Use 'Send dashboard login' to let them sign in.", "Could not add");
      if (done) {
        setForm(formOf());
        onAdded();
      }
    }}>
      <h3>Add a salesperson</h3>
      <StatusMessage status={action.status} />
      <PersonFields form={form} setForm={setForm} />
      <button className="btn btn-primary" disabled={action.busy}>Add salesperson</button>
    </form>
  );
}

/** Pick which clients are this salesperson's, or take one off them. */
function ClientPicker({ person, clients, onChanged }: { person: Salesperson; clients: SalesClient[]; onChanged: () => void }) {
  const all = useApi(() => listClients(), []);
  const [pick, setPick] = useState("");
  const action = useAction();
  const mine = new Set(clients.map((c) => c.tenant_id));
  const others = (all.data ?? []).filter((c) => !mine.has(c.tenant_id));
  return (
    <div className="sa-person-clients">
      <StatusMessage status={action.status} />
      <form className="sa-row" aria-label={`Add a client for ${person.name}`} onSubmit={async (e) => {
        e.preventDefault();
        if (!pick) return;
        if (await action.run(() => assignSalesClient(person.id, pick), "Client added.", "Could not add the client")) {
          setPick("");
          onChanged();
        }
      }}>
        <label>Add a client
          <select value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Choose a client…</option>
            {others.map((c) => (
              <option key={c.tenant_id} value={c.tenant_id}>{c.name}{c.salesperson ? ` (now ${c.salesperson})` : ""}</option>
            ))}
          </select>
        </label>
        <button className="btn" disabled={action.busy || !pick}>Add</button>
      </form>
      {clients.length > 0 && (
        <ul className="sa-person-client-list" aria-label={`${person.name}'s clients`}>
          {clients.map((c) => (
            <li key={c.tenant_id}>
              <span>{c.name}</span>
              <ConfirmButton className="btn" disabled={action.busy} confirmLabel="Remove"
                message={`Take ${c.name} off ${person.name}? ${person.name} earns no commission on its payments from now on.`}
                onConfirm={async () => { if (await action.run(() => unassignSalesClient(person.id, c.tenant_id), "Client removed.", "Could not remove")) onChanged(); }}>
                Remove
              </ConfirmButton>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** One salesperson: details, on/off, a dashboard login, their clients, and what they see. */
function PersonCard({ person, onChanged }: { person: Salesperson; onChanged: () => void }) {
  const [editing, setEditing] = useState(false);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<Form>(formOf(person));
  const [link, setLink] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const action = useAction();
  const detail = useApi(() => (open ? getSalesperson(person.id) : Promise.resolve(null as never)), [open, person.id]);
  const current = bodyOf(formOf(person), person.is_active) as SalespersonInput;
  const save = (body: Partial<SalespersonInput>) => action.run(() => editSalesperson(person.id, { ...current, ...body }), "Saved.", "Could not save");
  const message = link
    ? [
        `Hi ${person.name}, here is your Ecommee sales dashboard: your clients and your commission.`,
        `Sign in with ${person.email}. Choose your password here (works once, for 7 days): ${link}`,
        `After that, sign in at ${link.split("/reset-password")[0]}/signin and open Sales dashboard.`,
      ].join("\n")
    : "";
  const payout = person.upi_id ? `UPI ${person.upi_id}` : person.bank_account_number ? `Bank ****${person.bank_account_number.slice(-4)}` : null;
  return (
    <li className="panel sa-person">
      <div className="sa-person-top">
        <span className="sa-avatar" aria-hidden="true">{person.name.slice(0, 1).toUpperCase()}</span>
        <div className="sa-client-main">
          <strong>{person.name}</strong>
          <span className="muted">{[person.phone, person.email, person.city].filter(Boolean).join(" · ") || "No phone or email yet"}</span>
          <span className="sa-client-facts">
            <span className={`sa-pill ${person.is_active ? "sa-pill-ok" : "sa-pill-bad"}`}>{person.is_active ? "Active" : "Off"}</span>
            <span className={`sa-pill ${person.has_login ? "sa-pill-info" : "sa-pill-warn"}`}>{person.has_login ? "Has dashboard login" : "No login yet"}</span>
            <span className="muted">{person.clients} {person.clients === 1 ? "client" : "clients"}</span>
            {person.commission_amount != null && <span className="muted">{rupees(person.commission_amount)} per payment</span>}
            {payout && <span className="muted">Paid to {payout}</span>}
          </span>
        </div>
      </div>
      <StatusMessage status={action.status} />
      <div className="sa-row">
        <button type="button" className="btn" onClick={() => setOpen(!open)} aria-expanded={open}>{open ? "Hide clients & commission" : "Clients & commission"}</button>
        <button type="button" className="btn" onClick={() => { setForm(formOf(person)); setEditing(!editing); }} aria-expanded={editing}>Edit</button>
        <button type="button" className="btn" disabled={action.busy || !person.email || !person.is_active} title={!person.email ? "Add their email first" : undefined}
          onClick={async () => {
            const result = await action.run(() => salespersonLogin(person.id), `Login emailed to ${person.email}.`, "Could not send the login");
            if (result) {
              setLink(result.data.set_password_link);
              onChanged();
            }
          }}>
          {person.has_login ? "Send a new login link" : "Send dashboard login"}
        </button>
        <button type="button" className="btn" disabled={action.busy}
          onClick={async () => { if (await save({ is_active: !person.is_active })) onChanged(); }}>
          {person.is_active ? "Turn off" : "Turn on"}
        </button>
        {person.phone && <a className="btn" href={`tel:${person.phone}`}>Call</a>}
        <ConfirmButton className="btn danger" disabled={action.busy} confirmLabel="Remove"
          message={`Remove ${person.name}? Their ${person.clients} ${person.clients === 1 ? "client stays" : "clients stay"}, with no salesperson, and nobody earns commission on them from now on. Their past commission no longer shows in reports. This can't be undone.`}
          onConfirm={async () => { if (await action.run(() => deleteSalesperson(person.id), "Removed.", "Could not remove")) onChanged(); }}>
          Remove
        </ConfirmButton>
      </div>
      {!person.email && <p className="muted">Add their email (Edit) to give them a dashboard login.</p>}
      {link && (
        <div className="sa-invite" role="region" aria-label="Login link">
          <p><strong>Login link for {person.name}</strong> <span className="muted">(also emailed; works once, for 7 days)</span></p>
          <input readOnly value={link} aria-label="Set-password link" onFocus={(e) => e.target.select()} />
          <div className="sa-row">
            <button type="button" className="btn" onClick={async () => { try { await navigator.clipboard.writeText(message); setCopied(true); } catch { setCopied(false); } }}>{copied ? "Copied" : "Copy message"}</button>
            {person.phone && <a className="btn sa-wa" href={`${waLink(person.phone)}?text=${encodeURIComponent(message)}`} target="_blank" rel="noreferrer">Send on WhatsApp</a>}
          </div>
        </div>
      )}
      {editing && (
        <form aria-label={`Edit ${person.name}`} onSubmit={async (e) => {
          e.preventDefault();
          const body = bodyOf(form, person.is_active);
          if (typeof body === "string") return void action.setStatus({ type: "error", text: body });
          if (await save(body)) {
            setEditing(false);
            onChanged();
          }
        }}>
          <PersonFields form={form} setForm={setForm} />
          {person.has_login && form.email.trim().toLowerCase() !== (person.email ?? "") && (
            <p className="muted">A new email removes their current login. Send a new login link after saving.</p>
          )}
          <div className="sa-row"><button className="btn btn-primary" disabled={action.busy}>Save</button><button type="button" className="btn" onClick={() => setEditing(false)}>Cancel</button></div>
        </form>
      )}
      {open && (
        <div className="sa-person-detail">
          {detail.error && <div className="status status-error" role="alert">{detail.error}</div>}
          {!detail.data && !detail.error && <p className="muted">Loading…</p>}
          {detail.data && (
            <>
              <ClientPicker person={person} clients={detail.data.clients} onChanged={() => { detail.reload(); onChanged(); }} />
              <SalesOverviewView data={detail.data} teamView />
            </>
          )}
        </div>
      )}
    </li>
  );
}
