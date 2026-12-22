import { useState } from "react";
import {
  applicationsSummary, askForChanges, getApplicationDetail, listApplications, makeApplicationLive, setUpApplicationStore,
} from "../../api/platform";
import type { ApplicationDetail, ApplicationRow } from "../../api/platform";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import MakeLiveButton from "./MakeLiveButton";

const STATUS_LABELS: Record<ApplicationRow["status"], string> = {
  DRAFT: "Still filling in", SUBMITTED: "Waiting for review", CHANGES_REQUESTED: "Changes asked", LIVE: "Live",
};
const FILTERS: [string, string][] = [["", "All"], ["SUBMITTED", "Waiting"], ["CHANGES_REQUESTED", "Changes asked"], ["DRAFT", "Still filling in"], ["LIVE", "Live"]];
const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
const price = (value: number | string | undefined) => `₹${Number(value ?? 0).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—");

/** Sign-ups from ecommee.online: review each, set up its store from the answers, make it live. */
export default function ApplicationsTab() {
  const [status, setStatus] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const summary = useApi(() => applicationsSummary(), []);
  const rows = useApi(() => listApplications(status || undefined), [status]);
  const refresh = () => { summary.reload(); rows.reload(); };
  const s = summary.data;
  const tiles: [string, string | number][] = [
    ["Waiting for review", s?.waiting ?? "…"],
    ["Live in the last 7 days", s?.live_last_7_days ?? "…"],
    ["Received this month", s ? rupees(s.revenue_this_month) : "…"],
  ];
  return (
    <section className="applications" aria-label="Sign-ups">
      <ul className="applications-tiles" aria-label="Sign-ups at a glance">
        {tiles.map(([label, value]) => <li key={label} className="panel"><span>{label}</span><strong>{value}</strong></li>)}
      </ul>
      <div className="applications-filters" role="group" aria-label="Show">
        {FILTERS.map(([value, label]) => (
          <button key={label} type="button" className={status === value ? "chip active" : "chip"} aria-pressed={status === value} onClick={() => setStatus(value)}>{label}</button>
        ))}
      </div>
      {rows.error && <div className="status status-error" role="alert">{rows.error}</div>}
      {rows.data && !rows.data.length && <p className="muted">No sign-ups here yet.</p>}
      {rows.data && rows.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Store</th><th>Owner</th><th>Plan</th><th>Status</th><th>Payment</th><th>Sent</th><th /></tr></thead>
            <tbody>
              {rows.data.map((r) => (
                <tr key={r.brand_id}>
                  <td><strong>{r.brand_name}</strong><br /><small className="muted">{r.subdomain}</small></td>
                  <td>{r.owner_name}<br /><small className="muted">{r.owner_phone ?? r.owner_email}</small></td>
                  <td>{r.plan_code ?? "—"} <small className="muted">{r.billing_period}</small></td>
                  <td><span className={`application-status status-${r.status.toLowerCase()}`}>{STATUS_LABELS[r.status]}</span></td>
                  <td>{r.paid ? "Paid" : "Not paid"}</td>
                  <td>{day(r.submitted_at)}</td>
                  <td><button type="button" className="secondary" aria-label={`Open ${r.brand_name}`} onClick={() => setOpen(open === r.brand_id ? null : r.brand_id)}>{open === r.brand_id ? "Close" : "Open"}</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {open && <ApplicationPanel key={open} brandId={open} onChanged={refresh} />}
    </section>
  );
}

function ApplicationPanel({ brandId, onChanged }: { brandId: string; onChanged: () => void }) {
  const loaded = useApi(() => getApplicationDetail(brandId), [brandId]);
  const [detail, setDetail] = useState<ApplicationDetail | null>(null);
  const [note, setNote] = useState("");
  const action = useAction();
  const d = detail ?? loaded.data;
  if (loaded.error) return <div className="status status-error" role="alert">{loaded.error}</div>;
  if (!d) return <p className="state" role="status">Loading…</p>;
  const { shop = {}, look = {}, catalogue = {}, delivery = {} } = d.answers;
  const act = async (work: () => Promise<{ data: ApplicationDetail }>, done: string) => {
    const result = await action.run(work, done, "That didn't work");
    if (result?.data) { setDetail(result.data); onChanged(); }
  };
  const facts: [string, string | undefined][] = [
    ["Owner", `${d.owner_name ?? ""} · ${d.owner_phone ?? ""} · ${d.owner_email ?? ""}`],
    ["Plan", `${d.plan_code ?? "—"} (${d.billing_period}) · ${d.paid ? "Paid" : "Not paid"}`],
    ["Town", shop.town], ["Instagram", shop.instagram],
    ["Tagline", look.tagline], ["About", look.about],
    ["Categories", (catalogue.categories ?? []).join(", ")],
    ["Delivers to", delivery.area], ["Delivery charge", delivery.charge === undefined ? undefined : price(delivery.charge)],
    ["Delivery time", delivery.days], ["Returns", delivery.returns], ["Address", delivery.address],
    ["Support WhatsApp", delivery.support_whatsapp], ["Has Razorpay", delivery.razorpay_ready ? "Yes" : "No"],
  ];
  return (
    <section className="panel application-panel" aria-label={`${d.brand_name} sign-up`}>
      <StatusMessage status={action.status} />
      <div className="application-head">
        {look.logo_url && <img src={look.logo_url} alt={`${d.brand_name} logo`} className="application-logo" />}
        <div>
          <h2>{d.brand_name}</h2>
          <p className="muted">{STATUS_LABELS[d.status]}{d.set_up_at ? ` · Store set up ${day(d.set_up_at)}` : ""}{look.color ? ` · colour ${look.color}` : ""}</p>
        </div>
        {look.color && <span className="application-colour" style={{ background: look.color }} aria-hidden="true" />}
      </div>
      {d.missing.length > 0 && <div className="status status-error"><strong>Missing:</strong> {d.missing.join("; ")}</div>}
      {d.review_note && <p className="onboarding-note">Asked: {d.review_note}</p>}
      <dl className="application-facts">
        {facts.filter(([, v]) => v).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        <div><dt>Cash on delivery</dt><dd>Cash on delivery: {delivery.cod ? "Yes" : "No"}</dd></div>
      </dl>
      <h3>Products</h3>
      <ul className="application-products">
        {(catalogue.products ?? []).map((p, i) => (
          <li key={i}>
            <img src={p.photo_url} alt={p.name} />
            <strong>{p.name}</strong>
            <span>{price(p.price)}</span>
            <small className="muted">{p.category}</small>
          </li>
        ))}
      </ul>
      {d.status !== "LIVE" && (
        <div className="application-actions">
          <button type="button" className="secondary" disabled={action.busy} onClick={() => act(() => setUpApplicationStore(brandId), "Store set up from the answers. Products were added as drafts: add sizes and stock, then publish them.")}>Set up store</button>
          <MakeLiveButton action={action} run={(confirmUnpaid) => makeApplicationLive(brandId, confirmUnpaid)} onDone={(next) => { setDetail(next); onChanged(); }} />
          <label className="field">
            <span className="field-label">What should they change?</span>
            <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
          </label>
          <button type="button" className="secondary" disabled={action.busy || note.trim().length < 3} onClick={() => act(() => askForChanges(brandId, note.trim()), "Changes asked; the owner has been emailed.")}>Ask for changes</button>
        </div>
      )}
    </section>
  );
}
