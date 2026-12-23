import { useCallback, useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link, NavLink, Navigate, Route, Routes, useNavigate } from "react-router-dom";
import {
  changePassword, getCustomers, getLedger, getLinks, getMarketing, getMe, getNetwork, getOverview, getPayoutAccount, getPayouts,
  partnerSignedIn, partnerSignOut, requestPayout, rupees, savePayoutAccount, updateMe,
} from "../../api/partner";
import type { Customer, LedgerRow, Links, MarketingItem, Network, NetworkNode, Overview, Partner, PayoutAccount, PayoutRow } from "../../api/partner";
import logo from "../ecommee-auth/logo-white.svg";
import { partnerLinks } from "../../api/clientLinks";
import { useFlag } from "../../flags/FlagsContext";
import ClientLinks from "../client-links/ClientLinks";
import { Field } from "./PartnerAuth";
import PartnerTerms from "./PartnerTerms";
import Qr from "./Qr";
import "./partner.css";

const logoSrc = typeof logo === "string" ? logo : (logo as { src: string }).src;

const SECTIONS: { path: string; label: string }[] = [
  { path: "", label: "Overview" },
  { path: "links", label: "Share & invite" },
  { path: "new-client", label: "Create a client" },
  { path: "customers", label: "Customers" },
  { path: "network", label: "Your partners" },
  { path: "commissions", label: "Commissions" },
  { path: "rewards", label: "Referral rewards" },
  { path: "payouts", label: "Payouts" },
  { path: "marketing", label: "Marketing kit" },
  { path: "profile", label: "Profile" },
  { path: "help", label: "Help & terms" },
];

const date = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "—");

/** Load once, with loading and error states, and a way to reload after a change. */
function useLoad<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    load()
      .then((value) => { if (live) { setData(value); setError(null); } })
      .catch((e: unknown) => { if (live) setError(e instanceof Error ? e.message : String(e)); });
    return () => { live = false; };
  }, [load, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  return { data, error, reload };
}

function Loading<T>({ state, children }: { state: { data: T | null; error: string | null }; children: (data: T) => ReactNode }) {
  if (state.error) return <div className="status status-error" role="alert">{state.error}</div>;
  if (state.data === null) return <p className="muted" aria-live="polite">Loading…</p>;
  return <>{children(state.data)}</>;
}

export default function PartnerPortal() {
  const navigate = useNavigate();
  const [menu, setMenu] = useState(false);
  const me = useLoad(getMe);
  const linksOn = useFlag("client_links");
  if (!partnerSignedIn()) return <Navigate to="/partner/login" replace />;
  const signOut = () => { partnerSignOut(); navigate("/partner/login", { replace: true }); };
  const partner = me.data;
  const sections = SECTIONS.filter((s) => s.path !== "new-client" || (linksOn && partner?.can_create_links));

  return (
    <div className="pp">
      <header className="pp-top">
        <img src={logoSrc} alt="Ecommee" width={130} height={27} />
        <span className="pp-top-tag">Partner</span>
        <button type="button" className="pp-menu" aria-expanded={menu} aria-controls="pp-nav" onClick={() => setMenu(!menu)}>Menu</button>
      </header>
      <div className="pp-kasavu" aria-hidden="true" />
      <div className="pp-body">
        <nav id="pp-nav" className={`pp-nav${menu ? " open" : ""}`} aria-label="Partner portal">
          {partner && (
            <div className="pp-who">
              <strong>{partner.name}</strong>
              <span>Code {partner.referral_code}</span>
            </div>
          )}
          {sections.map((s) => (
            <NavLink key={s.path} to={s.path === "" ? "/partner" : `/partner/${s.path}`} end onClick={() => setMenu(false)}>{s.label}</NavLink>
          ))}
          <button type="button" className="pp-signout" onClick={signOut}>Log out</button>
        </nav>
        <main className="pp-main">
          {me.error && <div className="status status-error" role="alert">{me.error}</div>}
          {partner?.status === "pending" && (
            <div className="notice pp-banner">
              Your partner account is waiting for approval by the Ecommee team. You can share your links now; earnings are paid only after approval.
            </div>
          )}
          {partner?.status === "suspended" && <div className="status status-error">Your partner account is suspended. Contact support@ecommee.online.</div>}
          <Routes>
            <Route index element={<OverviewSection />} />
            <Route path="links" element={<LinksSection />} />
            {linksOn && partner?.can_create_links && <Route path="new-client" element={<ClientLinks api={partnerLinks} />} />}
            <Route path="customers" element={<CustomersSection />} />
            <Route path="network" element={<NetworkSection />} />
            <Route path="commissions" element={<LedgerSection kind="commissions" />} />
            <Route path="rewards" element={<LedgerSection kind="rewards" />} />
            <Route path="payouts" element={<PayoutsSection partner={partner} />} />
            <Route path="marketing" element={<MarketingSection />} />
            <Route path="profile" element={partner ? <ProfileSection partner={partner} onSaved={me.reload} /> : null} />
            <Route path="help" element={<HelpSection />} />
            <Route path="*" element={<Navigate to="/partner" replace />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}

function Head({ title, lead }: { title: string; lead?: string }) {
  return (
    <div className="pp-head">
      <h1>{title}</h1>
      {lead && <p className="muted">{lead}</p>}
    </div>
  );
}

function Stat({ label, value, hint, lead = false }: { label: string; value: string | number; hint?: string; lead?: boolean }) {
  return (
    <div className={`pp-stat${lead ? " lead" : ""}`}>
      <span className="pp-stat-label">{label}</span>
      <strong className="pp-stat-value">{value}</strong>
      {hint && <span className="pp-stat-hint">{hint}</span>}
    </div>
  );
}

function OverviewSection() {
  const state = useLoad(getOverview);
  return (
    <>
      <Head title="Overview" lead="Earnings appear when a customer's payment is verified, and wait 7 days before they can be paid." />
      <Loading state={state}>
        {(o: Overview) => (
          <>
            <div className="pp-stats">
              <Stat label="Total earnings" value={rupees(o.total_earnings)} lead />
              <Stat label="This month" value={rupees(o.this_month)} />
              <Stat label="Available to pay" value={rupees(o.available)} hint="Ask for a payout under Payouts" />
              <Stat label="Waiting" value={rupees(o.pending)} hint="In the 7-day hold or being checked" />
              <Stat label="Being paid" value={rupees(o.processing)} />
              <Stat label="Paid to you" value={rupees(o.paid)} />
            </div>
            <div className="pp-stats pp-stats-small">
              <Stat label="Sales commissions" value={rupees(o.sales_commissions)} />
              <Stat label="Referral rewards" value={rupees(o.referral_rewards)} />
              <Stat label="Customers" value={o.direct_customers} hint={`${o.active_customers} active · ${o.cancelled_customers} stopped`} />
              <Stat label="Partners you invited" value={`${o.direct_partners} of 3`} hint={`${o.invite_slots_left} ${o.invite_slots_left === 1 ? "place" : "places"} left`} />
            </div>
            <section className="pp-card">
              <h2>Earnings by month</h2>
              <Chart history={o.history} />
            </section>
          </>
        )}
      </Loading>
    </>
  );
}

function Chart({ history }: { history: { month: string; amount: number }[] }) {
  const max = Math.max(1, ...history.map((h) => h.amount));
  const label = (m: string) => new Date(`${m}-01T00:00:00`).toLocaleDateString("en-IN", { month: "short" });
  if (history.every((h) => h.amount === 0)) return <p className="muted">No earnings yet. They show here month by month.</p>;
  return (
    <div className="pp-chart" role="img" aria-label="Earnings for the last 12 months">
      {history.map((h) => (
        <div key={h.month} className="pp-bar" title={`${label(h.month)}: ${rupees(h.amount)}`}>
          <span className={h.amount > 0 ? undefined : "zero"} style={{ height: `${Math.max(h.amount > 0 ? 3 : 0, (h.amount / max) * 100)}%` }} />
          <small>{label(h.month)}</small>
        </div>
      ))}
    </div>
  );
}

function Copy({ text, label = "Copy" }: { text: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button type="button" onClick={() => {
      void navigator.clipboard?.writeText(text).then(() => { setDone(true); setTimeout(() => setDone(false), 1800); });
    }}>{done ? "Copied" : label}</button>
  );
}

function LinksSection() {
  const signupOpen = useFlag("public_signup");
  const state = useLoad(getLinks);
  return (
    <>
      <Head title="Share & invite" lead={signupOpen
        ? "Businesses who sign up through your link are linked to you. Share it on WhatsApp, print the QR, or read out your code."
        : "Businesses reach us on WhatsApp through your link, with your code in the message. Share it, print the QR, or read out your code."} />
      <Loading state={state}>
        {(l: Links) => {
          const customerText = `I use Ecommee to sell online. Get your own store, made for you: ${l.customer_link}`;
          return (
            <div className="pp-grid">
              <section className="pp-card">
                <h2>Your customer link</h2>
                <p className="muted">{signupOpen ? "For businesses: they sign up and pay through it." : "For businesses: it opens a WhatsApp chat with us. We then send them their private link to start."}</p>
                <div className="pp-link"><code>{l.customer_link}</code></div>
                <div className="pp-actions">
                  <Copy text={l.customer_link} label="Copy link" />
                  <Copy text={l.code} label={`Copy code ${l.code}`} />
                  <a className="btn primary" href={`https://wa.me/?text=${encodeURIComponent(customerText)}`} target="_blank" rel="noreferrer">Share on WhatsApp</a>
                </div>
                <Qr value={l.customer_link} label="QR code for your customer link" file={`ecommee-${l.code}.svg`} />
              </section>
              <section className="pp-card">
                <h2>Invite a partner</h2>
                {l.partner_link ? (
                  <>
                    <p className="muted">You can invite {l.slots_left} more. You don't earn for inviting; you get a one-time reward when their customers pay.</p>
                    <div className="pp-link"><code>{l.partner_link}</code></div>
                    <div className="pp-actions">
                      <Copy text={l.partner_link} label="Copy invite link" />
                      <a className="btn" href={`https://wa.me/?text=${encodeURIComponent(`Join Ecommee's partner programme with my invite: ${l.partner_link}`)}`} target="_blank" rel="noreferrer">Share on WhatsApp</a>
                    </div>
                  </>
                ) : (
                  <p className="muted">{l.active ? "You have invited 3 partners, the most allowed." : "You can invite partners once your account is approved."}</p>
                )}
              </section>
            </div>
          );
        }}
      </Loading>
    </>
  );
}

const STATUS_BADGE: Record<string, string> = { active: "badge-ok", "in setup": "badge-info", "awaiting payment": "badge-info", paused: "badge-warn", cancelled: "badge-bad" };

function CustomersSection() {
  const state = useLoad(getCustomers);
  return (
    <>
      <Head title="Customers" lead="Businesses that signed up with your link. You see their plan status, not their details or sales." />
      <Loading state={state}>
        {(rows: Customer[]) => rows.length === 0 ? <Empty text="No customers yet. Share your link to bring your first." /> : (
          <div className="pp-table">
            <table>
              <thead><tr><th>Business</th><th>Plan</th><th>Signed up</th><th>Status</th><th className="num">Per month</th><th className="num">Months paid</th><th className="num">Months left</th><th className="num">Earned</th></tr></thead>
              <tbody>
                {rows.map((c, i) => (
                  <tr key={`${c.business_name}-${i}`}>
                    <td data-label="Business"><strong>{c.business_name}</strong></td>
                    <td data-label="Plan">{c.plan ? c.plan[0] + c.plan.slice(1).toLowerCase() : "—"}</td>
                    <td data-label="Signed up">{date(c.registered_at)}</td>
                    <td data-label="Status"><span className={`badge ${STATUS_BADGE[c.subscription_status] ?? "badge-info"}`}>{c.subscription_status}</span></td>
                    <td data-label="Per month" className="num">{rupees(c.monthly_commission)}</td>
                    <td data-label="Months paid" className="num">{c.paid_commission_months}</td>
                    <td data-label="Months left" className="num">{c.months_left}</td>
                    <td data-label="Earned" className="num">{rupees(c.total_earned)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Loading>
    </>
  );
}

function NetworkSection() {
  const state = useLoad(getNetwork);
  return (
    <>
      <Head title="Your partners" lead="Up to 3 partners you invite, and the partners they invite. You get a one-time reward when their customers first pay." />
      <Loading state={state}>
        {(n: Network) => (
          <>
            <p className="pp-slots">{n.slots - n.slots_left} of {n.slots} places used</p>
            {n.partners.length === 0 ? <Empty text="You haven't invited any partners yet." /> : (
              <ul className="pp-tree">
                {n.partners.map((p, i) => (
                  <li key={i}>
                    <Node node={p} level="Invited by you" />
                    {p.partners && p.partners.length > 0 && (
                      <ul>{p.partners.map((g, j) => <li key={j}><Node node={g} level={`Invited by ${p.name}`} /></li>)}</ul>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </Loading>
    </>
  );
}

function Node({ node, level }: { node: NetworkNode; level: string }) {
  return (
    <div className="pp-node">
      <div>
        <strong>{node.name}</strong>
        <span className="muted">{level} · joined {date(node.joined_at)}{node.status !== "active" ? ` · ${node.status}` : ""}</span>
      </div>
      <div className="pp-node-figs">
        <span>{node.customers} customer{node.customers === 1 ? "" : "s"}</span>
        <strong>{rupees(node.rewards_to_you)} to you</strong>
      </div>
    </div>
  );
}

const KIND: Record<LedgerRow["kind"], string> = {
  sales_commission: "Commission", reward_level1: "Reward (your partner)", reward_level2: "Reward (their partner)", reversal: "Reversed",
};
const LEDGER_STATUS: Record<string, string> = {
  pending: "Waiting", approved: "Approved", available: "Available", processing: "Being paid", paid: "Paid", reversed: "Reversed", rejected: "Not paid",
};

function LedgerSection({ kind }: { kind: "commissions" | "rewards" }) {
  const load = useCallback(() => getLedger(kind), [kind]);
  const state = useLoad(load);
  const title = kind === "commissions" ? "Commissions" : "Referral rewards";
  const lead = kind === "commissions"
    ? "For each Basic customer you bring: ₹150 for every month they pay, for up to 12 paid months. Pro and Custom amounts are not set yet."
    : "One-time rewards when a customer of a partner you invited (₹100) or of their invitee (₹50) first pays.";
  return (
    <>
      <Head title={title} lead={lead} />
      <Loading state={state}>
        {(rows: LedgerRow[]) => rows.length === 0 ? <Empty text="Nothing here yet." /> : (
          <div className="pp-table">
            <table>
              <thead><tr><th>Date</th><th>Customer</th><th>Type</th>{kind === "commissions" && <th className="num">Month</th>}<th>Status</th><th className="num">Amount</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td data-label="Date">{date(r.created_at)}</td>
                    <td data-label="Customer">{r.customer ?? "—"}</td>
                    <td data-label="Type">{KIND[r.kind]}</td>
                    {kind === "commissions" && <td data-label="Month" className="num">{r.period_number ?? "—"}</td>}
                    <td data-label="Status">
                      {LEDGER_STATUS[r.status] ?? r.status}
                      {r.status === "pending" && r.hold_until && <span className="muted"> · from {date(r.hold_until)}</span>}
                    </td>
                    <td data-label="Amount" className="num">{rupees(r.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Loading>
    </>
  );
}

function PayoutsSection({ partner }: { partner: Partner | null }) {
  const account = useLoad(getPayoutAccount);
  const payouts = useLoad(getPayouts);
  const overview = useLoad(getOverview);
  const [editing, setEditing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const open = payouts.data?.some((p) => p.status === "requested" || p.status === "approved");
  const available = overview.data?.available ?? 0;

  async function ask() {
    setBusy(true); setError(null); setMessage(null);
    try {
      const p = await requestPayout();
      setMessage(`Payout of ${rupees(p.amount)} requested. We pay by hand after checking, usually within 7 working days.`);
      payouts.reload(); overview.reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Head title="Payouts" lead="We pay earnings that are available to your verified UPI ID or bank account, by hand, after checking them. Nothing is paid automatically." />
      <div className="pp-grid">
        <section className="pp-card">
          <h2>Where we pay you</h2>
          <Loading state={account}>
            {(a: PayoutAccount | null) => editing || !a ? (
              <PayoutAccountForm onSaved={() => { setEditing(false); account.reload(); }} onCancel={a ? () => setEditing(false) : undefined} />
            ) : (
              <>
                <p><strong>{a.holder_name}</strong><br />{a.method === "upi" ? "UPI" : "Bank"} · {a.masked}</p>
                <p>{a.verified ? <span className="badge badge-ok">Verified</span> : <span className="badge badge-warn">Being checked by our team</span>}</p>
                <button type="button" onClick={() => setEditing(true)}>Change</button>
                <p className="muted pp-small">Changing these details means we check them again before the next payout.</p>
              </>
            )}
          </Loading>
        </section>
        <section className="pp-card">
          <h2>Ask to be paid</h2>
          <p className="pp-big">{rupees(available)}</p>
          <p className="muted">available now</p>
          {message && <div className="status status-success" role="status">{message}</div>}
          {error && <div className="status status-error" role="alert">{error}</div>}
          <button type="button" className="primary" disabled={busy || !!open || available <= 0 || partner?.status !== "active" || !account.data?.verified} onClick={() => void ask()}>
            {busy ? "Asking…" : "Request payout"}
          </button>
          <p className="muted pp-small">
            {open ? "You have a payout in progress." : partner?.status !== "active" ? "Available once your account is approved." :
              !account.data?.verified ? "Add your payout details; we check them first." : available <= 0 ? "Nothing is available yet." : "One request at a time."}
          </p>
        </section>
      </div>
      <section className="pp-card">
        <h2>Payout history</h2>
        <Loading state={payouts}>
          {(rows: PayoutRow[]) => rows.length === 0 ? <p className="muted">No payouts yet.</p> : (
            <div className="pp-table">
              <table>
                <thead><tr><th>Asked</th><th>To</th><th>Status</th><th>Paid</th><th>Reference</th><th className="num">Amount</th></tr></thead>
                <tbody>
                  {rows.map((p) => (
                    <tr key={p.id}>
                      <td data-label="Asked">{date(p.requested_at)}</td>
                      <td data-label="To">{p.account_masked}</td>
                      <td data-label="Status">{p.status}{p.note ? <span className="muted"> · {p.note}</span> : null}</td>
                      <td data-label="Paid">{date(p.paid_at)}</td>
                      <td data-label="Reference">{p.reference ?? "—"}</td>
                      <td data-label="Amount" className="num">{rupees(p.amount)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Loading>
      </section>
    </>
  );
}

function PayoutAccountForm({ onSaved, onCancel }: { onSaved: () => void; onCancel?: () => void }) {
  const [method, setMethod] = useState<"upi" | "bank">("upi");
  const [form, setForm] = useState({ holder_name: "", upi_id: "", account_number: "", ifsc: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value });

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (form.holder_name.trim().length < 2) { setError("Enter the name on the account."); return; }
    if (method === "upi" && !/^[\w.-]{2,}@[a-zA-Z]{2,}$/.test(form.upi_id.trim())) { setError("Enter a UPI ID like name@bank."); return; }
    if (method === "bank" && (!/^\d{9,18}$/.test(form.account_number.trim()) || !/^[A-Za-z]{4}0[A-Za-z0-9]{6}$/.test(form.ifsc.trim()))) {
      setError("Check the account number (9–18 digits) and IFSC (like SBIN0001234)."); return;
    }
    setBusy(true); setError(null);
    try {
      await savePayoutAccount(method === "upi"
        ? { method, holder_name: form.holder_name.trim(), upi_id: form.upi_id.trim() }
        : { method, holder_name: form.holder_name.trim(), account_number: form.account_number.trim(), ifsc: form.ifsc.trim().toUpperCase() });
      onSaved();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="pp-form">
      <div className="pp-seg" role="radiogroup" aria-label="Payout method">
        {(["upi", "bank"] as const).map((m) => (
          <button key={m} type="button" role="radio" aria-checked={method === m} onClick={() => setMethod(m)}>{m === "upi" ? "UPI" : "Bank account"}</button>
        ))}
      </div>
      <Field label="Name on the account"><input value={form.holder_name} onChange={set("holder_name")} autoComplete="name" /></Field>
      {method === "upi" ? (
        <Field label="UPI ID"><input value={form.upi_id} onChange={set("upi_id")} placeholder="name@okbank" autoComplete="off" /></Field>
      ) : (
        <>
          <Field label="Account number"><input value={form.account_number} onChange={set("account_number")} inputMode="numeric" autoComplete="off" /></Field>
          <Field label="IFSC"><input value={form.ifsc} onChange={set("ifsc")} autoComplete="off" /></Field>
        </>
      )}
      <p className="muted pp-small">Stored encrypted. You and our payouts team see only the last digits.</p>
      {error && <div className="status status-error" role="alert">{error}</div>}
      <div className="pp-actions">
        <button className="primary" type="submit" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
        {onCancel && <button type="button" onClick={onCancel}>Cancel</button>}
      </div>
    </form>
  );
}

const KIT_LABEL: Record<string, string> = {
  brochure: "Brochures", poster: "Posters", pricing: "Pricing sheets", demo: "Demo stores", script: "What to say",
  feature: "Features", faq: "Questions customers ask", whatsapp: "WhatsApp messages",
};

function MarketingSection() {
  const state = useLoad(getMarketing);
  return (
    <>
      <Head title="Marketing kit" lead="Material you can share. Please don't promise customers anything Ecommee doesn't offer, or say they'll earn money." />
      <Loading state={state}>
        {(items: MarketingItem[]) => items.length === 0 ? <Empty text="The Ecommee team is preparing the kit. It will appear here." /> : (
          <div className="pp-kit">
            {Object.entries(items.reduce<Record<string, MarketingItem[]>>((acc, i) => { (acc[i.kind] ??= []).push(i); return acc; }, {})).map(([kind, list]) => (
              <section key={kind} className="pp-card">
                <h2>{KIT_LABEL[kind] ?? kind}</h2>
                {list.map((item) => (
                  <article key={item.id} className="pp-kit-item">
                    <strong>{item.title}</strong>
                    {item.body && <p className="pp-pre">{item.body}</p>}
                    <div className="pp-actions">
                      {item.body && <Copy text={item.body} label="Copy text" />}
                      {item.url && <a className="btn" href={item.url} target="_blank" rel="noreferrer">Open</a>}
                    </div>
                  </article>
                ))}
              </section>
            ))}
          </div>
        )}
      </Loading>
    </>
  );
}

function ProfileSection({ partner, onSaved }: { partner: Partner; onSaved: () => void }) {
  const [form, setForm] = useState({ name: partner.name, phone: partner.phone ?? "", city: partner.city ?? "" });
  const [pw, setPw] = useState({ current: "", next: "" });
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value });

  async function run(task: () => Promise<unknown>, done: string) {
    setBusy(true); setNote(null);
    try { await task(); setNote({ ok: true, text: done }); onSaved(); }
    catch (e) { setNote({ ok: false, text: e instanceof Error ? e.message : String(e) }); }
    finally { setBusy(false); }
  }

  return (
    <>
      <Head title="Profile" />
      {note && <div className={`status ${note.ok ? "status-success" : "status-error"}`} role={note.ok ? "status" : "alert"}>{note.text}</div>}
      <div className="pp-grid">
        <form className="pp-card pp-form" onSubmit={(e) => { e.preventDefault(); void run(() => updateMe({ name: form.name.trim(), phone: form.phone.trim(), city: form.city.trim() }), "Profile saved."); }}>
          <h2>Your details</h2>
          <Field label="Name"><input value={form.name} onChange={set("name")} /></Field>
          <Field label="Email" hint="Write to support@ecommee.online to change it."><input value={partner.email} disabled /></Field>
          <Field label="Phone"><input type="tel" value={form.phone} onChange={set("phone")} /></Field>
          <Field label="City"><input value={form.city} onChange={set("city")} /></Field>
          <p className="muted pp-small">Partner since {date(partner.created_at)} · code {partner.referral_code}</p>
          <button className="primary" type="submit" disabled={busy}>Save</button>
        </form>
        <form className="pp-card pp-form" onSubmit={(e) => {
          e.preventDefault();
          if (pw.next.length < 8) { setNote({ ok: false, text: "Use at least 8 characters for the new password." }); return; }
          void run(() => changePassword(pw.current, pw.next).then(() => setPw({ current: "", next: "" })), "Password changed. Other devices are signed out.");
        }}>
          <h2>Password</h2>
          <Field label="Current password"><input type="password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} autoComplete="current-password" /></Field>
          <Field label="New password"><input type="password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} autoComplete="new-password" /></Field>
          <button type="submit" disabled={busy}>Change password</button>
        </form>
      </div>
    </>
  );
}

function HelpSection() {
  return (
    <>
      <Head title="Help & terms" />
      <section className="pp-card">
        <h2>How earnings work</h2>
        <ul className="pp-list">
          <li>A business signs up with your link or code and pays. Its sign-up is linked to you once, and can't be moved to someone else.</li>
          <li>Basic plan: ₹150 for every month the business pays, for up to 12 paid months. Unpaid months earn nothing.</li>
          <li>If a partner you invited brings a business, you get ₹100 once when it first pays; if their invitee does, you get ₹50 once.</li>
          <li>Inviting partners earns nothing by itself. You can invite up to 3.</li>
          <li>Each earning waits 7 days (and until the store goes live). Refunded payments cancel what they earned.</li>
          <li>Payouts are made by hand to your verified UPI or bank account after you ask.</li>
          <li>Earnings depend on the businesses you bring. Ecommee does not promise any income.</li>
        </ul>
        <p><Link to="/partner/terms">Read the full partner terms</Link></p>
      </section>
      <section className="pp-card">
        <h2>Contact</h2>
        <p>Email <a href="mailto:support@ecommee.online">support@ecommee.online</a> with your partner code.</p>
      </section>
    </>
  );
}

function Empty({ text }: { text: string }) {
  return <div className="pp-card pp-empty"><p className="muted">{text}</p></div>;
}

export { PartnerTerms };
