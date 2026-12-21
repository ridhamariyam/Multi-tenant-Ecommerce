import { useState } from "react";
import type { FormEvent } from "react";
import {
  acquisitionCost, addKit, addRule, assignCustomer, decidePayout, deleteKit, ledgerCsv, listAlerts, listAttributions, listKit, listLedger,
  listPartners, listPayouts, listRules, partnerSummary, partnerTree, performance, rejectEntry, releaseEntries, resolveAlert, reverseEntry,
  addPartner, deletePartner, editPartner, partnerSetupLink, setPartnerStatus, settleNow, verifyPayoutAccount,
} from "../../api/partnersAdmin";
import type { AdminLedgerRow, AdminPartner, AdminPayout, KitInput, LedgerFilters, Rule, TreeNode } from "../../api/partnersAdmin";
import ConfirmButton from "../../components/common/ConfirmButton";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

const rupees = (paise: number | null) => (paise === null ? "not set" : `${paise < 0 ? "−" : ""}₹${(Math.abs(paise) / 100).toLocaleString("en-IN")}`);
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("en-GB") : "—");

type View = "partners" | "network" | "customers" | "ledger" | "payouts" | "rules" | "alerts" | "kit" | "reports";
const VIEWS: [View, string][] = [
  ["partners", "Partners"], ["network", "Network"], ["customers", "Customers"], ["ledger", "Ledger"], ["payouts", "Payouts"],
  ["rules", "Commission rules"], ["alerts", "Alerts"], ["kit", "Marketing kit"], ["reports", "Reports"],
];

/** The Referral Partner Program. Every change here is written to the platform audit log. */
export default function PartnersTab() {
  const summary = useApi(() => partnerSummary(), []);
  const [view, setView] = useState<View>("partners");
  const s = summary.data;
  return (
    <section aria-label="Partners" className="platform-partners">
      {s && !s.enabled && (
        <div className="notice">The programme is <strong>off</strong> (FEATURE_PARTNERS). Partners can't sign up or log in, and nothing is earned. Turn it on only after legal review.</div>
      )}
      {summary.error && <div className="status status-error" role="alert">{summary.error}</div>}
      {s && (
        <dl className="platform-totals">
          {([
            ["Partners", s.partners], ["To approve", s.pending_partners], ["Customers", s.customers],
            ["Waiting", rupees((s.ledger.pending ?? 0) + (s.ledger.approved ?? 0))], ["Available", rupees(s.ledger.available ?? 0)],
            ["Paid", rupees(s.ledger.paid ?? 0)], ["Open payouts", s.open_payouts], ["Open alerts", s.open_alerts],
          ] as [string, string | number][]).map(([label, value]) => (
            <div key={label} className="panel"><dt>{label}</dt><dd>{value}</dd></div>
          ))}
        </dl>
      )}
      <div className="chips" role="tablist" aria-label="Partner sections">
        {VIEWS.map(([key, label]) => (
          <button key={key} type="button" role="tab" aria-selected={view === key} className={`chip${view === key ? " active" : ""}`} onClick={() => setView(key)}>{label}</button>
        ))}
      </div>
      {view === "partners" ? <PartnerList onChange={summary.reload} /> : view === "network" ? <Network /> : view === "customers" ? <Customers /> :
        view === "ledger" ? <Ledger /> : view === "payouts" ? <Payouts onChange={summary.reload} /> : view === "rules" ? <Rules /> :
        view === "alerts" ? <Alerts onChange={summary.reload} /> : view === "kit" ? <MarketingKit /> : <Reports />}
    </section>
  );
}

function PartnerList({ onChange }: { onChange: () => void }) {
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const list = useApi(() => listPartners({ status, q }), [status, q]);
  const action = useAction();
  const [editing, setEditing] = useState<string | null>(null);
  const [shared, setShared] = useState<SharedLink | null>(null);
  async function act(p: AdminPartner, what: "approve" | "suspend" | "reactivate") {
    const reason = what === "suspend" ? window.prompt(`Why suspend ${p.name}? (shown in the audit log)`) ?? "" : undefined;
    if (what === "suspend" && !reason?.trim()) return;
    if (await action.run(() => setPartnerStatus(p.id, what, reason), `${p.name}: done`, "Could not update")) { list.reload(); onChange(); }
  }
  return (
    <>
      <InvitePartner />
      <AddPartner onAdded={(link) => { setShared(link); list.reload(); onChange(); }} />
      <div className="filters">
        <label>Status <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option><option value="pending">To approve</option><option value="active">Active</option><option value="suspended">Suspended</option>
        </select></label>
        <label>Search <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name, email or code" /></label>
      </div>
      <StatusMessage status={action.status} />
      {shared && <SetupLink {...shared} />}
      {list.error && <div className="status status-error" role="alert">{list.error}</div>}
      <div className="table-wrap"><table>
        <thead><tr><th>Partner</th><th>Code</th><th>Invited by</th><th>Joined</th><th>Status</th><th>Customers</th><th>Earned</th><th>Payout details</th><th /></tr></thead>
        <tbody>
          {list.data?.map((p) => (
            <tr key={p.id}>
              <td><strong>{p.name}</strong><br /><span className="muted">{p.email}{p.phone ? ` · ${p.phone}` : ""}{p.city ? ` · ${p.city}` : ""}</span></td>
              <td>{p.referral_code}</td>
              <td>{p.parent ? `${p.parent.name} (slot ${p.invite_slot})` : "—"}</td>
              <td>{day(p.created_at)}</td>
              <td>{p.status}{p.status_reason ? <span className="muted"> · {p.status_reason}</span> : null}</td>
              <td>{p.customers}</td>
              <td>{rupees(p.earned)}</td>
              <td>
                {p.payout_account ? <>{p.payout_account.holder_name}<br /><span className="muted">{p.payout_account.masked}</span><br />
                  {p.payout_account.verified ? "Verified" : (
                    <button type="button" className="link" disabled={action.busy} onClick={() => void action.run(() => verifyPayoutAccount(p.id), "Payout details verified", "Could not verify").then((r) => r && list.reload())}>
                      Mark verified
                    </button>
                  )}</> : "—"}
              </td>
              <td className="actions">
                <button type="button" disabled={action.busy} onClick={() => setEditing(editing === p.id ? null : p.id)} aria-expanded={editing === p.id}>Edit</button>
                {p.status === "pending" && <button type="button" disabled={action.busy} onClick={() => void act(p, "approve")}>Approve</button>}
                {p.status === "active" && <button type="button" disabled={action.busy} onClick={() => void act(p, "suspend")}>Suspend</button>}
                {p.status === "suspended" && <button type="button" disabled={action.busy} onClick={() => void act(p, "reactivate")}>Reactivate</button>}
                {p.status !== "suspended" && (
                  <button type="button" disabled={action.busy} title="Email a new link to choose a password (the old link stops working)"
                    onClick={async () => {
                      const r = await action.run(() => partnerSetupLink(p.id), `Set-password link emailed to ${p.email}`, "Could not send the link");
                      if (r) setShared({ name: p.name, phone: p.phone, link: r.data.setup_link });
                    }}>
                    Send password link
                  </button>
                )}
                <ConfirmButton disabled={action.busy} confirmLabel="Remove"
                  message={`Remove ${p.name}? Only a partner with no customers, earnings or invited partners can be removed; otherwise suspend them instead. This can't be undone.`}
                  onConfirm={async () => { if (await action.run(() => deletePartner(p.id), `${p.name} removed`, "Could not remove")) { list.reload(); onChange(); } }}>
                  Remove
                </ConfirmButton>
              </td>
            </tr>
          )).flatMap((row, i) => {
            const p = list.data![i];
            return editing === p.id
              ? [row, <tr key={`${p.id}-edit`}><td colSpan={9}><EditPartner partner={p} onDone={(saved) => { setEditing(null); if (saved) list.reload(); }} /></td></tr>]
              : [row];
          })}
          {list.data?.length === 0 && <tr><td colSpan={9} className="muted">No partners.</td></tr>}
        </tbody>
      </table></div>
    </>
  );
}

/** Correct a partner's name, email, phone or city (logged; a new email signs them out). */
function EditPartner({ partner, onDone }: { partner: AdminPartner; onDone: (saved: boolean) => void }) {
  const [form, setForm] = useState({ name: partner.name, email: partner.email, phone: partner.phone ?? "", city: partner.city ?? "" });
  const action = useAction();
  return (
    <form className="sa-person-fields" aria-label={`Edit ${partner.name}`} onSubmit={async (e) => {
      e.preventDefault();
      const body = { name: form.name.trim(), email: form.email.trim(), phone: form.phone.trim() || null, city: form.city.trim() || null };
      if (await action.run(() => editPartner(partner.id, body), "Partner saved", "Could not save")) onDone(true);
    }}>
      <StatusMessage status={action.status} />
      <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required maxLength={120} /></label>
      <label>Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required maxLength={255} /></label>
      <label>Phone<input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} inputMode="tel" maxLength={20} /></label>
      <label>City<input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} maxLength={80} /></label>
      {form.email.trim().toLowerCase() !== partner.email && <p className="muted">A new email signs the partner out; they sign in again with the new email and their password.</p>}
      <div className="sa-row"><button className="btn btn-primary" disabled={action.busy}>Save</button><button type="button" className="btn" onClick={() => onDone(false)}>Cancel</button></div>
    </form>
  );
}

interface SharedLink { name: string; phone: string | null; link: string }

/** A partner's set-password link (also emailed), to copy or send on WhatsApp. */
function SetupLink({ name, phone, link }: SharedLink) {
  const [copied, setCopied] = useState(false);
  const text = `Hi ${name}, you're now an Ecommee partner. Choose your password and read the partner terms here (works once, for 7 days): ${link}`;
  const wa = phone ? `https://wa.me/${phone.replace(/\D/g, "").replace(/^(\d{10})$/, "91$1")}` : "https://wa.me/";
  return (
    <div className="panel sa-invite" role="region" aria-label="Set-password link">
      <p><strong>Set-password link for {name}</strong> <span className="muted">(also emailed; works once, for 7 days)</span></p>
      <input readOnly value={link} aria-label="Set-password link" onFocus={(e) => e.target.select()} />
      <div className="sa-row">
        <button type="button" className="btn" onClick={async () => { try { await navigator.clipboard.writeText(text); setCopied(true); } catch { setCopied(false); } }}>{copied ? "Copied" : "Copy message"}</button>
        <a className="btn sa-wa" href={`${wa}?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">Send on WhatsApp</a>
      </div>
    </div>
  );
}

/** Add a partner yourself: approved straight away; they choose a password and accept the terms from the emailed link. */
function AddPartner({ onAdded }: { onAdded: (link: SharedLink) => void }) {
  const empty = { name: "", email: "", phone: "", city: "" };
  const [form, setForm] = useState(empty);
  const action = useAction();
  return (
    <form className="panel sa-person-form" aria-label="Add a partner" onSubmit={async (e) => {
      e.preventDefault();
      const body = { name: form.name.trim(), email: form.email.trim(), phone: form.phone.trim() || null, city: form.city.trim() || null };
      const r = await action.run(() => addPartner(body), `Added. A link to choose a password was emailed to ${body.email}.`, "Could not add");
      if (r) {
        onAdded({ name: body.name, phone: body.phone, link: r.data.setup_link });
        setForm(empty);
      }
    }}>
      <h3>Add a partner</h3>
      <p className="muted">They're approved straight away. They can sign in once they've chosen a password and accepted the partner terms from the link.</p>
      <StatusMessage status={action.status} />
      <div className="sa-person-fields">
        <label>Name<input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required maxLength={120} /></label>
        <label>Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required maxLength={255} /></label>
        <label>Phone<input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} inputMode="tel" maxLength={20} /></label>
        <label>City<input value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} maxLength={80} /></label>
      </div>
      <button className="btn btn-primary" disabled={action.busy}>Add partner</button>
    </form>
  );
}

/** The sign-up link to send someone who wants to become a partner (they accept the terms themselves; then approve them here). */
function InvitePartner() {
  const [copied, setCopied] = useState(false);
  const link = `${window.location.origin}/admin/partner/register`;
  const text = `Join the Ecommee partner programme: sign up here, accept the partner terms, and we'll approve you. ${link}`;
  return (
    <div className="panel sa-invite" role="region" aria-label="Invite a partner">
      <p><strong>Invite a partner</strong> <span className="muted">Send this link. They sign up and accept the partner terms; you approve them below. Their dashboard is at {window.location.origin}/admin/partner.</span></p>
      <input readOnly value={link} aria-label="Partner sign-up link" onFocus={(e) => e.target.select()} />
      <div className="sa-row">
        <button type="button" className="btn" onClick={async () => { try { await navigator.clipboard.writeText(text); setCopied(true); } catch { setCopied(false); } }}>{copied ? "Copied" : "Copy message"}</button>
        <a className="btn sa-wa" href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">Send on WhatsApp</a>
      </div>
    </div>
  );
}

function Network() {
  const tree = useApi(() => partnerTree(), []);
  const render = (nodes: TreeNode[]) => (
    <ul className="partner-tree">
      {nodes.map((n) => (
        <li key={n.id}><strong>{n.name}</strong> <span className="muted">{n.code} · {n.status} · {n.customers} customers</span>{n.children.length > 0 && render(n.children)}</li>
      ))}
    </ul>
  );
  if (tree.error) return <div className="status status-error" role="alert">{tree.error}</div>;
  return tree.data ? (tree.data.length ? render(tree.data) : <p className="muted">No partners yet.</p>) : <p className="muted">Loading…</p>;
}

function Customers() {
  const rows = useApi(() => listAttributions(), []);
  const action = useAction();
  const [form, setForm] = useState({ tenant_id: "", code: "", reason: "" });
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (await action.run(() => assignCustomer(form), "Customer attributed", "Could not attribute")) { setForm({ tenant_id: "", code: "", reason: "" }); rows.reload(); }
  }
  return (
    <>
      <p className="muted">Which business came from which partner. A customer is linked once and is never moved to another partner.</p>
      <div className="table-wrap"><table>
        <thead><tr><th>Business</th><th>Partner</th><th>Code</th><th>How</th><th>Status</th><th>Plan / terms</th><th>Ended</th></tr></thead>
        <tbody>
          {rows.data?.map((a) => (
            <tr key={a.id}>
              <td>{a.business}<br /><span className="muted">{day(a.created_at)}</span></td>
              <td>{a.partner}</td><td>{a.code}</td>
              <td>{a.source}{a.assigned_by ? <span className="muted"> · {a.assigned_by}</span> : null}</td>
              <td>{a.status}</td>
              <td>{a.contract ? `${a.contract.plan_code}: ${rupees(a.contract.monthly_commission)} × ${a.contract.commission_months}` : "—"}</td>
              <td>{a.contract?.ended_at ? `${day(a.contract.ended_at)} · ${a.contract.end_reason}` : "—"}</td>
            </tr>
          ))}
          {rows.data?.length === 0 && <tr><td colSpan={7} className="muted">No attributed customers yet.</td></tr>}
        </tbody>
      </table></div>
      <h3>Attribute an existing customer</h3>
      <p className="muted">Only for a business with no partner yet, e.g. one that forgot the link. Earnings start from its next verified payment. Audited.</p>
      <form className="form-grid" onSubmit={submit}>
        <label>Brand ID <input value={form.tenant_id} onChange={(e) => setForm({ ...form, tenant_id: e.target.value.trim() })} required /></label>
        <label>Partner code <input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value.trim().toUpperCase() })} required /></label>
        <label className="field-wide">Reason <input value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} required minLength={5} /></label>
        <button type="submit" className="primary" disabled={action.busy}>Attribute</button>
      </form>
      <StatusMessage status={action.status} />
    </>
  );
}

function Ledger() {
  const [filters, setFilters] = useState<LedgerFilters>({ status: "approved" });
  const rows = useApi(() => listLedger(filters), [JSON.stringify(filters)]);
  const [picked, setPicked] = useState<Set<string>>(new Set());
  const action = useAction();
  const set = (key: keyof LedgerFilters) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setFilters({ ...filters, [key]: e.target.value || undefined });
  const done = () => { setPicked(new Set()); rows.reload(); };
  const ask = (row: AdminLedgerRow, what: "reject" | "reverse") => {
    const reason = window.prompt(`${what === "reject" ? "Reject" : "Reverse"} ${rupees(row.amount)} for ${row.partner}. Reason (audited):`) ?? "";
    if (reason.trim().length < 3) return;
    void action.run(() => (what === "reject" ? rejectEntry(row.id, reason) : reverseEntry(row.id, reason)), "Done", "Could not update").then((r) => r && done());
  };
  return (
    <>
      <div className="filters">
        <label>Status <select value={filters.status ?? ""} onChange={set("status")}>
          <option value="">All</option>{["pending", "approved", "available", "processing", "paid", "reversed", "rejected"].map((s) => <option key={s}>{s}</option>)}
        </select></label>
        <label>Type <select value={filters.kind ?? ""} onChange={set("kind")}>
          <option value="">All</option><option value="sales_commission">Commission</option><option value="reward_level1">Reward L1</option>
          <option value="reward_level2">Reward L2</option><option value="reversal">Reversal</option>
        </select></label>
        <label>From <input type="date" value={filters.date_from ?? ""} onChange={set("date_from")} /></label>
        <label>Before <input type="date" value={filters.date_to ?? ""} onChange={set("date_to")} /></label>
        <button type="button" onClick={() => void action.run(() => ledgerCsv(filters), null, "Could not export")}>Export CSV</button>
        <button type="button" onClick={() => void action.run(() => settleNow(), "Hold periods checked", "Could not settle").then((r) => r && rows.reload())}>Approve finished holds</button>
        <button type="button" className="primary" disabled={!picked.size || action.busy}
          onClick={() => void action.run(() => releaseEntries([...picked]), `${picked.size} made available`, "Could not release").then((r) => r && done())}>
          Make {picked.size || ""} available
        </button>
      </div>
      <StatusMessage status={action.status} />
      {rows.error && <div className="status status-error" role="alert">{rows.error}</div>}
      <div className="table-wrap"><table>
        <thead><tr><th /><th>Date</th><th>Partner</th><th>Customer</th><th>Type</th><th>Month</th><th>Status</th><th>Amount</th><th /></tr></thead>
        <tbody>
          {rows.data?.map((r) => (
            <tr key={r.id}>
              <td>{r.status === "approved" && r.kind !== "reversal" && (
                <input type="checkbox" aria-label={`Pick ${r.partner} ${rupees(r.amount)}`} checked={picked.has(r.id)} onChange={(e) => {
                  const next = new Set(picked); if (e.target.checked) next.add(r.id); else next.delete(r.id); setPicked(next);
                }} />
              )}</td>
              <td>{day(r.created_at)}</td><td>{r.partner}</td><td>{r.customer ?? "—"}</td><td>{r.kind}</td><td>{r.period_number ?? "—"}</td>
              <td>{r.status}{r.status === "pending" && r.hold_until ? <span className="muted"> · hold to {day(r.hold_until)}</span> : null}{r.note ? <span className="muted"> · {r.note}</span> : null}</td>
              <td>{rupees(r.amount)}</td>
              <td className="actions">
                {["pending", "approved", "available"].includes(r.status) && r.kind !== "reversal" && <button type="button" className="link" onClick={() => ask(r, "reject")}>Reject</button>}
                {!["reversed", "rejected"].includes(r.status) && r.kind !== "reversal" && <button type="button" className="link" onClick={() => ask(r, "reverse")}>Reverse</button>}
              </td>
            </tr>
          ))}
          {rows.data?.length === 0 && <tr><td colSpan={9} className="muted">Nothing matches.</td></tr>}
        </tbody>
      </table></div>
    </>
  );
}

function Payouts({ onChange }: { onChange: () => void }) {
  const [status, setStatus] = useState("requested");
  const rows = useApi(() => listPayouts(status || undefined), [status]);
  const action = useAction();
  async function decide(p: AdminPayout, what: "approve" | "paid" | "failed" | "reject") {
    let reference: string | undefined;
    let note: string | undefined;
    if (what === "paid") {
      reference = window.prompt(`Paid ${rupees(p.amount)} to ${p.partner} (${p.account_masked}) by hand? Enter the UPI/bank reference (UTR):`)?.trim();
      if (!reference) return;
    } else if (what !== "approve") {
      note = window.prompt(`Why ${what === "failed" ? "did the transfer fail" : "reject this payout"}? The money goes back to the partner's available balance.`)?.trim();
      if (!note) return;
    }
    if (await action.run(() => decidePayout(p.id, { action: what, reference, note }), "Payout updated", "Could not update")) { rows.reload(); onChange(); }
  }
  return (
    <>
      <p className="muted">Payouts are transferred by hand (UPI or bank) outside Ecommee, then recorded here with the transfer reference. Nothing is sent automatically.</p>
      <div className="filters"><label>Status <select value={status} onChange={(e) => setStatus(e.target.value)}>
        <option value="">All</option>{["requested", "approved", "paid", "failed", "rejected"].map((s) => <option key={s}>{s}</option>)}
      </select></label></div>
      <StatusMessage status={action.status} />
      <div className="table-wrap"><table>
        <thead><tr><th>Asked</th><th>Partner</th><th>To</th><th>Amount</th><th>Status</th><th>Reference</th><th /></tr></thead>
        <tbody>
          {rows.data?.map((p) => (
            <tr key={p.id}>
              <td>{day(p.requested_at)}</td><td>{p.partner}</td><td>{p.account_masked}</td><td>{rupees(p.amount)}</td>
              <td>{p.status}{p.decided_by ? <span className="muted"> · {p.decided_by}</span> : null}{p.note ? <span className="muted"> · {p.note}</span> : null}</td>
              <td>{p.reference ?? "—"}</td>
              <td className="actions">
                {p.status === "requested" && <><button type="button" disabled={action.busy} onClick={() => void decide(p, "approve")}>Approve</button>
                  <button type="button" className="link" disabled={action.busy} onClick={() => void decide(p, "reject")}>Reject</button></>}
                {p.status === "approved" && <><button type="button" className="primary" disabled={action.busy} onClick={() => void decide(p, "paid")}>Record paid</button>
                  <button type="button" className="link" disabled={action.busy} onClick={() => void decide(p, "failed")}>Failed</button></>}
              </td>
            </tr>
          ))}
          {rows.data?.length === 0 && <tr><td colSpan={7} className="muted">No payouts.</td></tr>}
        </tbody>
      </table></div>
    </>
  );
}

const toPaise = (v: string) => (v.trim() === "" ? null : Math.round(Number(v) * 100));

function Rules() {
  const rules = useApi(() => listRules(), []);
  const action = useAction();
  const [form, setForm] = useState({ plan_code: "BASIC", effective_from: "", monthly: "", months: "12", l1: "", l2: "", hold: "7", note: "" });
  const set = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setForm({ ...form, [k]: e.target.value });
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!form.effective_from) return;
    const body = {
      plan_code: form.plan_code, effective_from: new Date(form.effective_from).toISOString(), enabled: true,
      monthly_commission: toPaise(form.monthly), commission_months: Number(form.months), level1_reward: toPaise(form.l1),
      level2_reward: toPaise(form.l2), hold_days: Number(form.hold), note: form.note || null,
    } as Omit<Rule, "id" | "version" | "created_by">;
    if (!window.confirm(`Add ${form.plan_code} rule from ${form.effective_from}? It applies to customers whose first payment comes after that time; existing customers keep their terms.`)) return;
    if (await action.run(() => addRule(body), "Rule saved", "Could not save")) rules.reload();
  }
  return (
    <>
      <p className="muted">Rules are versioned and never edited. Each customer's terms are frozen at its first payment. A blank amount means "not decided": nothing is earned.</p>
      <div className="table-wrap"><table>
        <thead><tr><th>Plan</th><th>Version</th><th>From</th><th>Per month</th><th>Months</th><th>Reward L1</th><th>Reward L2</th><th>Hold</th><th>Note</th><th>By</th></tr></thead>
        <tbody>{rules.data?.map((r) => (
          <tr key={r.id}>
            <td>{r.plan_code}</td><td>v{r.version}</td><td>{day(r.effective_from)}</td><td>{rupees(r.monthly_commission)}</td><td>{r.commission_months}</td>
            <td>{rupees(r.level1_reward)}</td><td>{rupees(r.level2_reward)}</td><td>{r.hold_days} days</td><td>{r.note ?? "—"}</td><td>{r.created_by}</td>
          </tr>
        ))}</tbody>
      </table></div>
      <h3>New rule version</h3>
      <form className="form-grid" onSubmit={submit}>
        <label>Plan <select value={form.plan_code} onChange={set("plan_code")}><option>BASIC</option><option>PRO</option><option>CUSTOM</option></select></label>
        <label>Starts <input type="datetime-local" value={form.effective_from} onChange={set("effective_from")} required /></label>
        <label>Per paid month (₹) <input type="number" min="0" step="1" value={form.monthly} onChange={set("monthly")} /></label>
        <label>Paid months <input type="number" min="0" max="120" value={form.months} onChange={set("months")} /></label>
        <label>Reward L1 (₹) <input type="number" min="0" step="1" value={form.l1} onChange={set("l1")} /></label>
        <label>Reward L2 (₹) <input type="number" min="0" step="1" value={form.l2} onChange={set("l2")} /></label>
        <label>Hold (days) <input type="number" min="0" max="365" value={form.hold} onChange={set("hold")} /></label>
        <label className="field-wide">Note <input value={form.note} onChange={set("note")} /></label>
        <button type="submit" className="primary" disabled={action.busy}>Add version</button>
      </form>
      <StatusMessage status={action.status} />
    </>
  );
}

function Alerts({ onChange }: { onChange: () => void }) {
  const rows = useApi(() => listAlerts(), []);
  const action = useAction();
  return (
    <>
      <p className="muted">Things a person should look at: self-referrals, partial refunds, payments the rules don't cover (yearly, other plans), plan changes.</p>
      <StatusMessage status={action.status} />
      <div className="table-wrap"><table>
        <thead><tr><th>When</th><th>Kind</th><th>What</th><th /></tr></thead>
        <tbody>
          {rows.data?.map((a) => (
            <tr key={a.id}>
              <td>{day(a.created_at)}</td><td>{a.kind}</td><td>{a.message}</td>
              <td><button type="button" className="link" disabled={action.busy} onClick={() => void action.run(() => resolveAlert(a.id), "Resolved", "Could not resolve").then((r) => { if (r) { rows.reload(); onChange(); } })}>Resolve</button></td>
            </tr>
          ))}
          {rows.data?.length === 0 && <tr><td colSpan={4} className="muted">No open alerts.</td></tr>}
        </tbody>
      </table></div>
    </>
  );
}

const KIT_KINDS = ["brochure", "poster", "pricing", "demo", "script", "feature", "faq", "whatsapp"];

function MarketingKit() {
  const items = useApi(() => listKit(), []);
  const action = useAction();
  const blank: KitInput = { kind: "whatsapp", title: "", body: "", url: "", sort_order: 0, is_published: true };
  const [form, setForm] = useState<KitInput>(blank);
  async function submit(e: FormEvent) {
    e.preventDefault();
    const body = { ...form, body: form.body || null, url: form.url || null };
    if (await action.run(() => addKit(body), "Added", "Could not add")) { setForm(blank); items.reload(); }
  }
  return (
    <>
      <p className="muted">What partners can share. Describe Ecommee accurately; no income promises, and nothing that isn't live yet.</p>
      <div className="table-wrap"><table>
        <thead><tr><th>Kind</th><th>Title</th><th>Text / link</th><th /></tr></thead>
        <tbody>{items.data?.map((k) => (
          <tr key={k.id}>
            <td>{k.kind}</td><td>{k.title}{!k.is_published && <span className="muted"> (hidden)</span>}</td>
            <td>{k.body ? <span className="muted">{k.body.slice(0, 120)}{k.body.length > 120 ? "…" : ""}</span> : null}{k.url ? <><br /><a href={k.url} target="_blank" rel="noreferrer">{k.url}</a></> : null}</td>
            <td><button type="button" className="link" onClick={() => window.confirm(`Remove "${k.title}"?`) && void action.run(() => deleteKit(k.id), "Removed", "Could not remove").then((r) => r && items.reload())}>Remove</button></td>
          </tr>
        ))}</tbody>
      </table></div>
      <h3>Add an item</h3>
      <form className="form-grid" onSubmit={submit}>
        <label>Kind <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>{KIT_KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
        <label>Title <input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required minLength={2} /></label>
        <label className="field-wide">Text <textarea rows={4} value={form.body ?? ""} onChange={(e) => setForm({ ...form, body: e.target.value })} /></label>
        <label className="field-wide">Link (https://) <input value={form.url ?? ""} onChange={(e) => setForm({ ...form, url: e.target.value })} pattern="https://.*" /></label>
        <button type="submit" className="primary" disabled={action.busy}>Add</button>
      </form>
      <StatusMessage status={action.status} />
    </>
  );
}

function Reports() {
  const perf = useApi(() => performance(), []);
  const cac = useApi(() => acquisitionCost(), []);
  return (
    <>
      <h3>Partner earnings per customer, by plan</h3>
      <p className="muted">What partners earned (not reversed or rejected) for the customers they brought: the programme's acquisition cost.</p>
      <div className="table-wrap"><table>
        <thead><tr><th>Plan</th><th>Customers</th><th>Partner earnings</th><th>Per customer</th></tr></thead>
        <tbody>{cac.data?.map((r) => <tr key={r.plan_code}><td>{r.plan_code}</td><td>{r.customers}</td><td>{rupees(r.partner_earnings)}</td><td>{rupees(r.per_customer)}</td></tr>)}</tbody>
      </table></div>
      <h3>By partner</h3>
      <div className="table-wrap"><table>
        <thead><tr><th>Partner</th><th>Status</th><th>Customers</th><th>Earned</th></tr></thead>
        <tbody>{perf.data?.map((r) => <tr key={r.partner_id}><td>{r.partner}</td><td>{r.status}</td><td>{r.customers}</td><td>{rupees(r.earned)}</td></tr>)}</tbody>
      </table></div>
    </>
  );
}
