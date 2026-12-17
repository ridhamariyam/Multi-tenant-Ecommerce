import { useState } from "react";
import { getPlatformSettings, savePlatformSettings } from "../../api/billing";
import { addSalesperson, commissionReport, editSalesperson, listSalespeople } from "../../api/clients";
import type { Salesperson } from "../../api/clients";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN")}`;
const thisMonth = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" }).slice(0, 7);

/** Salespeople (a name on each client, no login) and the commission they're owed each month. */
export default function SalesTab() {
  const people = useApi(() => listSalespeople(), []);
  const [month, setMonth] = useState(thisMonth());
  const report = useApi(() => commissionReport(month), [month]);
  return (
    <section aria-label="Sales" className="platform-sales">
      <DefaultCommission />
      <h3>Salespeople</h3>
      <AddPerson onAdded={people.reload} />
      {people.data && (
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">Name</th><th scope="col">Phone</th><th scope="col">Clients</th><th scope="col">Active</th></tr></thead>
            <tbody>{people.data.map((p) => <PersonRow key={p.id} person={p} onChanged={people.reload} />)}</tbody>
          </table>
        </div>
      )}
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

function AddPerson({ onAdded }: { onAdded: () => void }) {
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const action = useAction();
  return (
    <form className="form platform-inline-form" onSubmit={async (e) => {
      e.preventDefault();
      const done = await action.run(() => addSalesperson({ name: name.trim(), phone: phone.trim() || null, is_active: true }), "Added.", "Could not add");
      if (done) {
        setName("");
        setPhone("");
        onAdded();
      }
    }}>
      <StatusMessage status={action.status} />
      <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Name" aria-label="Name" required maxLength={120} />
      <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="Phone (optional)" aria-label="Phone" maxLength={20} />
      <button className="btn" disabled={action.busy}>Add salesperson</button>
    </form>
  );
}

function PersonRow({ person, onChanged }: { person: Salesperson; onChanged: () => void }) {
  const action = useAction();
  return (
    <tr>
      <td>{person.name}</td>
      <td>{person.phone ?? "—"}</td>
      <td>{person.clients}</td>
      <td>
        <label className="checkbox">
          <input type="checkbox" checked={person.is_active} disabled={action.busy} onChange={async (e) => {
            await action.run(() => editSalesperson(person.id, { name: person.name, phone: person.phone, is_active: e.target.checked }), null, "Could not save");
            onChanged();
          }} /> Active
        </label>
      </td>
    </tr>
  );
}
