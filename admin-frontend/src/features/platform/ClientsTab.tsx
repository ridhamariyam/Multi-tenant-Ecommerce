import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { listClients } from "../../api/clients";
import type { Client } from "../../api/clients";
import { useApi } from "../../hooks/useApi";
import { ClientStoreDialog } from "./PlatformConsole";

export const day = (iso: string | null | undefined) =>
  iso ? new Date(iso.length === 10 ? `${iso}T00:00:00` : iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "—";

/** One plain line for where a client stands, and how urgent it is. */
export function clientStatus(c: Client): { label: string; tone: "ok" | "warn" | "bad" | "info" } {
  if (c.closed_at) return { label: "Closed", tone: "bad" };
  if (c.paused) return { label: c.paused_by_team ? "Paused by us" : "Paused: payment missed", tone: "bad" };
  if (c.billing_exempt) return { label: "Demo · never billed", tone: "info" };
  if (c.in_setup) return { label: c.setup.stage_label, tone: "warn" };
  if (!c.published) return { label: "Not public yet", tone: "warn" };
  return { label: "Live", tone: "ok" };
}

/** Days until the next payment is due (negative when overdue), or null. */
export const daysToPay = (c: Client) =>
  c.next_payment_at ? Math.ceil((new Date(c.next_payment_at).getTime() - Date.now()) / 86_400_000) : null;

type Filter = "all" | "setup" | "live" | "due" | "paused" | "closed";
const FILTERS: { key: Filter; label: string; test: (c: Client) => boolean }[] = [
  { key: "all", label: "All", test: (c) => !c.closed_at },
  { key: "setup", label: "Being set up", test: (c) => !c.closed_at && c.in_setup && !c.billing_exempt },
  { key: "live", label: "Live", test: (c) => !c.in_setup && !c.paused && c.published },
  { key: "due", label: "Payment due soon", test: (c) => { if (c.closed_at) return false; const d = daysToPay(c); return d !== null && d <= 7; } },
  { key: "paused", label: "Paused", test: (c) => c.paused && !c.closed_at },
  { key: "closed", label: "Closed", test: (c) => !!c.closed_at },
];

/** Every client store as a card: tap one to manage it. */
export default function ClientsTab() {
  const clients = useApi(() => listClients(), []);
  const deleted = (useLocation().state as { deleted?: string } | null)?.deleted;
  const [filter, setFilter] = useState<Filter>("all");
  const [search, setSearch] = useState("");
  const [settingUp, setSettingUp] = useState(false);
  if (clients.error) return <div className="status status-error" role="alert">{clients.error}</div>;
  if (!clients.data) return <div className="state">Loading clients…</div>;
  const words = search.trim().toLowerCase();
  const open = clients.data.filter((c) => !c.closed_at).length;
  const active = FILTERS.find((f) => f.key === filter)!;
  const rows = clients.data
    .filter(active.test)
    .filter((c) => !words || `${c.name} ${c.subdomain ?? ""} ${c.owner_name ?? ""} ${c.owner_email ?? ""} ${c.owner_phone ?? ""}`.toLowerCase().includes(words));
  return (
    <section aria-label="Clients" className="sa-page">
      <div className="sa-page-head">
        <div>
          <h1>Clients</h1>
          <p className="muted">{open} store{open === 1 ? "" : "s"}. Tap one to manage it.</p>
        </div>
        <button type="button" className="primary" onClick={() => setSettingUp(true)}>+ Set up a client store</button>
      </div>
      {deleted && <div className="status status-success" role="status">{deleted} was deleted.</div>}
      <input className="sa-search" type="search" placeholder="Search by store, owner, email or phone" value={search} onChange={(e) => setSearch(e.target.value)} aria-label="Search clients" />
      <div className="sa-chips" role="group" aria-label="Show">
        {FILTERS.filter((f) => f.key !== "closed" || clients.data!.some(f.test)).map((f) => (
          <button key={f.key} type="button" className={`chip${filter === f.key ? " active" : ""}`} aria-pressed={filter === f.key} onClick={() => setFilter(f.key)}>
            {f.label} <span className="sa-chip-count">{clients.data!.filter(f.test).length}</span>
          </button>
        ))}
      </div>
      {rows.length === 0 && <div className="state">No clients match.</div>}
      <ul className="sa-client-list">
        {rows.map((c) => <ClientCard key={c.tenant_id} client={c} />)}
      </ul>
      {settingUp && <ClientStoreDialog onClose={() => { setSettingUp(false); clients.reload(); }} />}
    </section>
  );
}

function ClientCard({ client: c }: { client: Client }) {
  const status = clientStatus(c);
  const due = daysToPay(c);
  return (
    <li>
      <Link to={`/clients/${c.tenant_id}`} className="sa-client-card panel">
        <span className="sa-avatar" aria-hidden="true">{c.name.trim().charAt(0).toUpperCase()}</span>
        <span className="sa-client-main">
          <strong>{c.name}</strong>
          <span className="muted">{c.owner_name || c.owner_email || c.subdomain || c.slug}</span>
        </span>
        <span className="sa-client-facts">
          <span className={`sa-pill sa-pill-${status.tone}`}>{status.label}</span>
          <span className="muted">{c.plan_name ?? "No plan"}</span>
          {due !== null && !c.paused && !c.closed_at && <span className={due <= 3 ? "sa-due-soon" : "muted"}>{due < 0 ? `Overdue ${-due}d` : due === 0 ? "Pay today" : `Pays in ${due}d`}</span>}
          {c.open_notifications > 0 && <span className="sa-pill sa-pill-bad">{c.open_notifications} to do</span>}
        </span>
        <span className="sa-chevron" aria-hidden="true">›</span>
      </Link>
    </li>
  );
}
