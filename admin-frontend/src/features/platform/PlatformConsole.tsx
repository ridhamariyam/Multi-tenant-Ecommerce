import { useEffect, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import {
  assignTemplate,
  createClientStore,
  platformTemplates,
  getTwoStep,
  platformBrands,
  platformCheckDomain,
  platformDomains,
  platformOverview,
  platformSystem,
  platformVerifyDomain,
  reinstateBrand,
  suspendBrand,
} from "../../api/platform";
import {
  assignPlan,
  getCustomTerms,
  getPlatformSettings,
  listPlanFeatures,
  listPlans,
  platformUsage,
  recordPayment,
  saveCustomTerms,
  savePlan,
  savePlatformSettings,
} from "../../api/billing";
import type { FeatureInfo, Plan, PlanTerms, PlatformSettings } from "../../api/billing";
import type { ClientStoreCreated, ClientStoreInput, TwoStepStatus } from "../../api/platform";
import { useAuth } from "../../auth/AuthContext";
import ConfirmButton from "../../components/common/ConfirmButton";
import Modal from "../../components/common/Modal";
import Pagination from "../../components/common/Pagination";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import type { DomainCheck, PlatformBrand, PlatformDomain } from "../../types/platform";
import ApplicationsTab from "./ApplicationsTab";
import ClientsTab, { clientStatus, daysToPay } from "./ClientsTab";
import ClientPage from "./ClientPage";
import EmailsList from "./EmailsList";
import { listClients, listNotifications } from "../../api/clients";
import NavIcon from "../../layouts/NavIcon";
import logoWhite from "../ecommee-auth/logo-white.svg";
import logoDark from "../ecommee-auth/logo.svg";
import InboxTab from "./InboxTab";
import DuplicatePayments from "./DuplicatePayments";
import PartnersTab from "./PartnersTab";
import ClientLinksTab from "../client-links/ClientLinksTab";
import { useFlag } from "../../flags/FlagsContext";
import SalesTab from "./SalesTab";
import { TwoStepCard } from "./TwoStep";
import "./platform.css";

const srcOf = (img: unknown) => (typeof img === "string" ? img : (img as { src: string }).src);
const logoSrc = srcOf(logoWhite);
const logoDarkSrc = srcOf(logoDark);


/**
 * The Ecommee operator console: platform totals, brands (suspend / reinstate)
 * and custom domains (DNS check, manual approval). Counts only -- brands'
 * orders and customers are not visible here. Every action is written to the
 * affected brand's activity log.
 */
export default function PlatformConsole() {
  const { merchant, checking, logout } = useAuth();
  // Two-step login is required for super admins: until it is on, only its setup is shown (the API refuses the rest).
  const [twoStep, setTwoStep] = useState<TwoStepStatus | null | "error">(null);
  const isAdmin = !!merchant?.is_platform_admin;
  const linksOn = useFlag("client_links");
  useEffect(() => {
    if (!isAdmin) return;
    let live = true;
    getTwoStep().then((r) => live && setTwoStep(r.data)).catch(() => live && setTwoStep("error"));
    return () => { live = false; };
  }, [isAdmin]);

  if (checking) return <div className="state">Checking your session…</div>;
  // Paths are relative to /superadmin; the login page explains a non-operator account.
  if (!merchant || !merchant.is_platform_admin) return <Navigate to="/login" replace />;
  if (twoStep === null) return <div className="state">Checking your session…</div>;
  if (twoStep !== "error" && twoStep.required && !twoStep.enabled) {
    return (
      <div className="sa-gate">
        <div className="panel sa-gate-card">
          <div className="sa-gate-top">
            <img src={logoDarkSrc} alt="Ecommee" width={130} height={27} className="sa-gate-logo" />
            <button type="button" className="link" onClick={() => logout()}>Sign out</button>
          </div>
          <h1>Turn on two-step login</h1>
          <p className="muted">One time only. Signed in as {merchant.email}.</p>
          <TwoStepCard onEnabled={() => setTwoStep({ ...twoStep, enabled: true })} />
        </div>
      </div>
    );
  }
  return (
    <SuperAdminShell>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/clients" element={<ClientsTab />} />
        <Route path="/clients/:id" element={<ClientPage />} />
        {/* undefined: the switches are still loading, so a reload of this page must not bounce home. */}
        {linksOn !== false && <Route path="/client-links" element={linksOn ? <ClientLinksTab /> : <div className="state">Loading…</div>} />}
        <Route path="/emails" element={<Page title="Emails" hint="Everything Ecommee emailed to clients, newest first. Delivery details are in Resend."><EmailsList /></Page>} />
        <Route path="/inbox" element={<Page title="Inbox" hint="Requests from clients: Razorpay help, domains, changes, missed payments."><InboxTab /></Page>} />
        <Route path="/sales" element={<Page title="Sales" hint="Salespeople and their commission."><SalesTab /></Page>} />
        <Route path="/plans" element={<Page title="Plans & prices" hint="Prices, limits and features of each plan, plan tax and Custom quotes."><PlansTab /></Page>} />
        <Route path="/domains" element={<Page title="Custom domains" hint="Clients' own web addresses waiting to be checked."><DomainsTab /></Page>} />
        <Route path="/applications" element={<Page title="Sign-ups" hint="Shops that signed up on ecommee.online."><ApplicationsTab /></Page>} />
        <Route path="/partners" element={<Page title="Partners"><PartnersTab /></Page>} />
        <Route path="/accounts" element={<Page title="All accounts" hint="Every brand: change plan or look, record a payment, suspend."><BrandsTab /></Page>} />
        <Route path="/system" element={<Page title="System" hint="Background jobs, providers and your two-step login."><SystemTab /></Page>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </SuperAdminShell>
  );
}

function Page({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="sa-page">
      <div className="sa-page-head"><div><h1>{title}</h1>{hint && <p className="muted">{hint}</p>}</div></div>
      {children}
    </section>
  );
}

const NAV: { to: string; label: string; icon: string }[][] = [
  [
    { to: "/", label: "Home", icon: "/" },
    { to: "/clients", label: "Clients", icon: "/customers" },
    { to: "/client-links", label: "Client links", icon: "/setup" },
    { to: "/inbox", label: "Inbox", icon: "/campaigns" },
    { to: "/emails", label: "Emails", icon: "/activity" },
  ],
  [
    { to: "/applications", label: "Sign-ups", icon: "/setup" },
    { to: "/sales", label: "Sales", icon: "/reports" },
    { to: "/plans", label: "Plans & prices", icon: "/billing" },
    { to: "/domains", label: "Domains", icon: "/domain" },
  ],
  [
    { to: "/partners", label: "Partners", icon: "/team" },
    { to: "/accounts", label: "All accounts", icon: "/store" },
    { to: "/system", label: "System", icon: "/settings" },
  ],
];
const GROUP_TITLES = ["", "Business", "More"];

/** The same frame as the client dashboard: menu on the left (a drawer on phones), a title bar, the page. */
function SuperAdminShell({ children }: { children: ReactNode }) {
  const { merchant, logout } = useAuth();
  const linksOn = useFlag("client_links");
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const inbox = useApi(() => listNotifications("OPEN"), [pathname]);
  const openCount = inbox.data?.length ?? 0;
  const title = pathname.startsWith("/clients/") ? "Client" : NAV.flat().find((n) => (n.to === "/" ? pathname === "/" : pathname.startsWith(n.to)))?.label ?? "Home";
  const close = () => setOpen(false);
  return (
    <div className="admin-layout sa-layout">
      <nav id="sa-navigation" className={`admin-sidebar${open ? " open" : ""}`} aria-label="Super admin sections">
        <div className="brand"><img className="brand-logo" src={logoSrc} alt="Ecommee" width={163} height={34} /><span className="brand-workspace">Super admin</span></div>
        <button type="button" className="sidebar-close" onClick={close} aria-label="Close menu">×</button>
        <div className="sidebar-navigation">
          {NAV.map((group, i) => (
            <div key={i}>
              {GROUP_TITLES[i] && <div className="nav-group">{GROUP_TITLES[i]}</div>}
              {group.filter((n) => linksOn || n.to !== "/client-links").map((n) => (
                <NavLink key={n.to} to={n.to} end={n.to === "/"} onClick={close}>
                  <NavIcon path={n.icon} /><span>{n.label}</span>
                  {n.to === "/inbox" && openCount > 0 && <span className="sa-nav-count">{openCount}</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </div>
        <div className="sa-sidebar-foot">
          <span className="muted">{merchant?.email}</span>
          <a href="/admin/brands">My own stores</a>
          <button type="button" className="link" onClick={() => logout()}>Sign out</button>
        </div>
      </nav>
      {open && <button type="button" className="sidebar-backdrop" aria-label="Dismiss menu" onClick={close} />}
      <div className="admin-main">
        <header className="admin-header">
          <button className="menu-toggle" onClick={() => setOpen((v) => !v)} aria-label="Toggle menu" aria-expanded={open} aria-controls="sa-navigation">☰</button>
          <div className="header-location"><strong>{title}</strong></div>
          <Link to="/inbox" className="header-icon-button sa-bell" aria-label={`Inbox, ${openCount} open`}>
            <NavIcon path="/campaigns" />{openCount > 0 && <span className="sa-bell-count">{openCount}</span>}
          </Link>
        </header>
        <main className="admin-content">{children}</main>
      </div>
    </div>
  );
}

/** First screen: the numbers, then a short list of what needs doing today. */
function HomePage() {
  const clients = useApi(() => listClients(), []);
  const inbox = useApi(() => listNotifications("OPEN"), []);
  const [settingUp, setSettingUp] = useState(false);
  const todo: { key: string; to: string; text: string; tone: "bad" | "warn" | "info" }[] = [];
  for (const c of clients.data ?? []) {
    const due = daysToPay(c);
    if (c.paused) todo.push({ key: `p${c.tenant_id}`, to: `/clients/${c.tenant_id}`, text: `${c.name} is paused${c.paused_reason ? `: ${c.paused_reason}` : ""}`, tone: "bad" });
    else if (due !== null && due < 0) todo.push({ key: `o${c.tenant_id}`, to: `/clients/${c.tenant_id}`, text: `${c.name}: payment ${-due} day${due === -1 ? "" : "s"} overdue`, tone: "bad" });
    else if (due !== null && due <= 3) todo.push({ key: `d${c.tenant_id}`, to: `/clients/${c.tenant_id}`, text: `${c.name}: payment due ${due === 0 ? "today" : `in ${due} day${due === 1 ? "" : "s"}`}`, tone: "warn" });
    const left = c.setup.deadline_days_left;
    if (c.in_setup && !c.billing_exempt && left !== null && left <= 2) todo.push({ key: `s${c.tenant_id}`, to: `/clients/${c.tenant_id}`, text: `${c.name}: setup deadline ${left < 0 ? "passed" : left === 0 ? "is today" : `in ${left} day${left === 1 ? "" : "s"}`}`, tone: left < 0 ? "bad" : "warn" });
  }
  const openNotes = inbox.data ?? [];
  return (
    <section className="sa-page" aria-label="Home">
      <div className="sa-page-head">
        <div><h1>Hello{" "}👋</h1><p className="muted">Here&apos;s what needs you today.</p></div>
        <button type="button" className="primary" onClick={() => setSettingUp(true)}>+ Set up a client store</button>
      </div>
      <Overview />
      <DuplicatePayments />
      <div className="sa-home-grid">
        <div className="panel sa-card">
          <div className="sa-card-head"><h2>To do</h2><span className="muted">{todo.length + openNotes.length}</span></div>
          {clients.loading && !clients.data && <p className="muted">Loading…</p>}
          {clients.data && todo.length + openNotes.length === 0 && <p className="muted">All clear. Nothing needs you right now.</p>}
          <ul className="sa-todo">
            {todo.map((t) => <li key={t.key}><Link to={t.to}><span className={`sa-dot sa-dot-${t.tone}`} aria-hidden="true" />{t.text}<span className="sa-chevron" aria-hidden="true">›</span></Link></li>)}
            {openNotes.slice(0, 6).map((n) => (
              <li key={n.id}><Link to={n.tenant_id ? `/clients/${n.tenant_id}` : "/inbox"}><span className="sa-dot sa-dot-info" aria-hidden="true" />{n.title}<span className="sa-chevron" aria-hidden="true">›</span></Link></li>
            ))}
          </ul>
          {openNotes.length > 6 && <Link to="/inbox" className="sa-more">See all {openNotes.length} in Inbox ›</Link>}
        </div>
        <div className="panel sa-card">
          <div className="sa-card-head"><h2>Clients</h2><Link to="/clients" className="sa-more">See all ›</Link></div>
          <ul className="sa-todo">
            {(clients.data ?? []).slice(0, 6).map((c) => {
              const st = clientStatus(c);
              return <li key={c.tenant_id}><Link to={`/clients/${c.tenant_id}`}><span className="sa-avatar sa-avatar-sm" aria-hidden="true">{c.name.trim().charAt(0).toUpperCase()}</span>{c.name}<span className={`sa-pill sa-pill-${st.tone}`}>{st.label}</span><span className="sa-chevron" aria-hidden="true">›</span></Link></li>;
            })}
          </ul>
        </div>
      </div>
      {settingUp && <ClientStoreDialog onClose={() => { setSettingUp(false); clients.reload(); }} />}
    </section>
  );
}

export function Overview() {
  const totals = useApi(() => platformOverview(), []);
  if (totals.error) return <div className="status status-error" role="alert">{totals.error}</div>;
  const d = totals.data;
  const cards: [string, number | undefined][] = [
    ["Brands", d?.brands_total],
    ["Active", d?.brands_active],
    ["Suspended", d?.brands_suspended],
    ["Live stores", d?.stores_published],
    ["Domains to verify", d?.domains_pending],
    ["Merchant accounts", d?.merchant_accounts],
  ];
  return (
    <dl className="platform-totals">
      {cards.map(([label, value]) => (
        <div key={label} className="panel">
          <dt>{label}</dt>
          <dd>{value ?? "…"}</dd>
        </div>
      ))}
    </dl>
  );
}

export function BrandsTab() {
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState({ page: 1, search: "", status: "" });
  const brands = useApi(() => platformBrands({ page: query.page, page_size: 20, search: query.search || undefined, status: query.status || undefined }), [query]);
  const [suspending, setSuspending] = useState<PlatformBrand | null>(null);
  const [paying, setPaying] = useState<PlatformBrand | null>(null);
  const [settingUp, setSettingUp] = useState(false);
  const action = useAction();

  return (
    <section aria-label="Brands">
      <div className="platform-client-bar">
        <button type="button" className="primary" onClick={() => setSettingUp(true)}>Set up a client store</button>
      </div>
      <form
        className="platform-filters"
        onSubmit={(e) => { e.preventDefault(); setQuery({ ...query, page: 1, search: search.trim() }); }}
      >
        <input type="search" aria-label="Search brands" placeholder="Search by name or slug" value={search} onChange={(e) => setSearch(e.target.value)} />
        <select aria-label="Status" value={query.status} onChange={(e) => setQuery({ ...query, page: 1, status: e.target.value })}>
          <option value="">All statuses</option>
          <option value="ACTIVE">Active</option>
          <option value="SUSPENDED">Suspended</option>
        </select>
        <button type="submit">Search</button>
      </form>
      <StatusMessage status={action.status} />
      {brands.error && <div className="status status-error" role="alert">{brands.error}</div>}
      {brands.loading && !brands.data && <div className="state">Loading brands…</div>}
      {brands.data?.length === 0 && <div className="state">No brands match.</div>}
      <ul className="platform-list">
        {brands.data?.map((row) => {
          const suspended = row.brand.status !== "ACTIVE";
          return (
            <li key={row.brand.id} className="panel platform-row">
              <div className="platform-row-main">
                <strong>{row.brand.name}</strong>
                <span className="muted">{row.brand.slug} · {row.member_count} member{row.member_count === 1 ? "" : "s"} · since {new Date(row.brand.created_at).toLocaleDateString("en-IN", { dateStyle: "medium" })}</span>
                {row.store && <a href={row.store.url} target="_blank" rel="noreferrer">{row.store.url.replace(/^https?:\/\//, "")} ↗</a>}
                {suspended && row.suspension_reason && <span className="platform-reason">Suspended: {row.suspension_reason}</span>}
              </div>
              <div className="platform-row-badges">
                <PlanPicker brandId={row.brand.id} brandName={row.brand.name} current={row.plan_code ?? null} onChanged={() => brands.reload()} />
                {row.store && <TemplatePicker brandId={row.brand.id} brandName={row.brand.name} current={row.store.theme} onChanged={() => brands.reload()} />}
                <span className={`badge ${suspended ? "badge-bad" : "badge-ok"}`}>{suspended ? "Suspended" : "Active"}</span>
                {row.store && <span className={`badge ${row.store.published ? "badge-ok" : "badge-warn"}`}>{row.store.published ? "Live" : "Unpublished"}</span>}
              </div>
              {row.plan_code && (
                <button type="button" onClick={() => setPaying(row)} disabled={action.busy}>Record payment</button>
              )}
              {suspended ? (
                <ConfirmButton
                  className="primary"
                  message={`Reinstate ${row.brand.name}? Its store and team regain access immediately.`}
                  confirmLabel="Reinstate"
                  disabled={action.busy}
                  onConfirm={async () => {
                    if (await action.run(() => reinstateBrand(row.brand.id), `${row.brand.name} reinstated.`, "Could not reinstate")) brands.reload();
                  }}
                >
                  Reinstate
                </ConfirmButton>
              ) : (
                <button type="button" className="danger" onClick={() => setSuspending(row)} disabled={action.busy}>Suspend</button>
              )}
            </li>
          );
        })}
      </ul>
      <Pagination meta={brands.meta} onPageChange={(page) => setQuery({ ...query, page })} />
      {settingUp && <ClientStoreDialog onClose={() => { setSettingUp(false); brands.reload(); }} />}
      {paying && (
        <RecordPaymentDialog
          brand={paying}
          onClose={() => setPaying(null)}
          onDone={(text) => { setPaying(null); action.setStatus({ type: "success", text }); brands.reload(); }}
        />
      )}
      {suspending && (
        <SuspendDialog
          brand={suspending}
          onClose={() => setSuspending(null)}
          onDone={() => { setSuspending(null); brands.reload(); }}
        />
      )}
    </section>
  );
}

const EMPTY_CLIENT: ClientStoreInput = {
  owner_name: "", owner_email: "", owner_phone: "", store_name: "", subdomain: "", description: "", support_phone: "",
};

/** A store for a client who paid us directly: their account gets no password; they choose one from the emailed link. */
export function ClientStoreDialog({ onClose }: { onClose: () => void }) {
  const [form, setForm] = useState<ClientStoreInput>(EMPTY_CLIENT);
  const [made, setMade] = useState<ClientStoreCreated | null>(null);
  const [copied, setCopied] = useState(false);
  const action = useAction();
  const set = (key: keyof ClientStoreInput, value: string) =>
    setForm({ ...form, [key]: key === "subdomain" ? value.toLowerCase().replace(/[^a-z0-9-]/g, "") : value });
  async function submit(e: FormEvent) {
    e.preventDefault();
    const blankToNull = (v?: string | null) => (v && v.trim() ? v.trim() : null);
    const result = await action.run(
      () => createClientStore({
        ...form,
        owner_name: form.owner_name.trim(),
        owner_email: form.owner_email.trim(),
        store_name: form.store_name.trim(),
        owner_phone: blankToNull(form.owner_phone),
        description: blankToNull(form.description),
        support_phone: blankToNull(form.support_phone),
      }),
      null,
      "Could not set up the store",
    );
    if (result) setMade(result.data);
  }
  const field = (key: keyof ClientStoreInput, label: string, props: Record<string, unknown> = {}) => (
    <label className="field">
      <span className="field-label">{label}</span>
      <input value={form[key] ?? ""} onChange={(e) => set(key, e.target.value)} {...props} />
    </label>
  );
  if (made) {
    const store = made.brand.store;
    return (
      <Modal title={`${made.brand.brand.name} is set up`} onClose={onClose}>
        <div className="form">
          {store && <p>Store: <a href={store.url} target="_blank" rel="noreferrer">{store.url.replace(/^https?:\/\//, "")} ↗</a> (private until it is paid for, or you set the plan below).</p>}
          {made.set_password_link ? (
            <>
              <p>
                We emailed the owner a link to choose their password (it works once, for 7 days). You can also send it on
                WhatsApp. Nobody else knows their password; they can change it later under Profile.
              </p>
              <div className="platform-client-link">
                <input readOnly aria-label="Set-password link" value={made.set_password_link} onFocus={(e) => e.target.select()} />
                <button type="button" onClick={async () => {
                  try { await navigator.clipboard.writeText(made.set_password_link ?? ""); setCopied(true); } catch { setCopied(false); }
                }}>{copied ? "Copied" : "Copy"}</button>
              </div>
            </>
          ) : (
            <p>That email already had an Ecommee account, so the store was added to it. The owner signs in with their usual password.</p>
          )}
          <p className="muted">Next: set the plan in this list (Custom for special prices; terms under Plans → Custom quotes).</p>
          <div className="platform-dialog-actions"><button type="button" className="primary" onClick={onClose}>Done</button></div>
        </div>
      </Modal>
    );
  }
  return (
    <Modal title="Set up a client store" onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <p>For a client who paid you directly. They get an email to choose their own password.</p>
        {field("owner_name", "Owner name", { required: true, maxLength: 150 })}
        {field("owner_email", "Owner email", { required: true, type: "email" })}
        {field("owner_phone", "Owner WhatsApp", { type: "tel", maxLength: 20 })}
        {field("store_name", "Store name", { required: true, maxLength: 150 })}
        {field("subdomain", "Store address (letters, numbers, hyphens)", { required: true, minLength: 2, maxLength: 63, placeholder: "yourshop" })}
        {field("support_phone", "Customer support WhatsApp (if different)", { type: "tel", maxLength: 20 })}
        <label className="field">
          <span className="field-label">About the shop</span>
          <textarea value={form.description ?? ""} onChange={(e) => set("description", e.target.value)} maxLength={2000} rows={3} />
        </label>
        <StatusMessage status={action.status} />
        <div className="platform-dialog-actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={action.busy}>Set up store</button>
        </div>
      </form>
    </Modal>
  );
}

/** Today's date in India, as yyyy-mm-dd for a date input. */
function todayInIndia(): string {
  return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" });
}

/**
 * Operator: record money a brand paid us outside online checkout (UPI, bank
 * transfer, payment link). A plan payment activates the plan or extends it by
 * one billing period, which keeps the store open; a setup fee is recorded on
 * its own. Receipts are numbered by the server.
 */
export function RecordPaymentDialog({ brand, onClose, onDone }: { brand: PlatformBrand; onClose: () => void; onDone: (text: string) => void }) {
  const planCode = brand.plan_code ?? "";
  const [kind, setKind] = useState<"plan" | "setup_fee">("plan");
  const [period, setPeriod] = useState<"monthly" | "yearly">("monthly");
  const [rupees, setRupees] = useState("");
  const [paidOn, setPaidOn] = useState(todayInIndia);
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const action = useAction();
  const amount = Math.round(Number(rupees) * 100);
  const valid = Number.isFinite(amount) && amount > 0 && reference.trim().length >= 3 && !!paidOn;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    const input = {
      kind, plan_code: planCode, billing_period: period, amount,
      // Midday in India, so the date never shifts a day either way.
      paid_at: `${paidOn}T12:00:00+05:30`,
      reference: reference.trim(), note: note.trim() || null,
    };
    const response = await action.run(() => recordPayment(brand.brand.id, input), null, "Could not record the payment");
    if (!response) return;
    const paid = response.data;
    const until = paid.period_end
      ? ` Paid until ${new Date(paid.period_end).toLocaleDateString("en-IN", { dateStyle: "medium", timeZone: "Asia/Kolkata" })}.`
      : "";
    onDone(`Receipt ${paid.receipt_number} recorded for ${brand.brand.name}.${until}`);
  }

  return (
    <Modal title={`Record a payment from ${brand.brand.name}`} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <p>
          For money received outside online checkout. A plan payment activates the {planCode} plan or extends it by one
          {" "}{period === "yearly" ? "year" : "month"}, so the store stays open. If the setup fee is still unpaid, it is
          taken out of the first plan payment.
        </p>
        <label className="field">
          <span className="field-label">What was paid</span>
          <select value={kind} onChange={(e) => setKind(e.target.value as "plan" | "setup_fee")}>
            <option value="plan">Plan ({planCode})</option>
            <option value="setup_fee">Setup fee only</option>
          </select>
        </label>
        {kind === "plan" && (
          <label className="field">
            <span className="field-label">Billing period</span>
            <select value={period} onChange={(e) => setPeriod(e.target.value as "monthly" | "yearly")}>
              <option value="monthly">Monthly</option>
              <option value="yearly">Yearly</option>
            </select>
          </label>
        )}
        <label className="field">
          <span className="field-label">Amount received (₹)</span>
          <input type="number" inputMode="decimal" min="1" step="0.01" value={rupees} onChange={(e) => setRupees(e.target.value)} required />
        </label>
        <label className="field">
          <span className="field-label">Paid on</span>
          <input type="date" value={paidOn} max={todayInIndia()} onChange={(e) => setPaidOn(e.target.value)} required />
        </label>
        <label className="field">
          <span className="field-label">Reference (UPI ref, bank ref or payment link id)</span>
          <input value={reference} onChange={(e) => setReference(e.target.value)} minLength={3} maxLength={100} required />
        </label>
        <label className="field">
          <span className="field-label">Note (optional)</span>
          <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} rows={2} />
        </label>
        <StatusMessage status={action.status} />
        <div className="platform-dialog-actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={!valid || action.busy}>Record payment</button>
        </div>
      </form>
    </Modal>
  );
}

export function SuspendDialog({ brand, onClose, onDone }: { brand: PlatformBrand; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const action = useAction();
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!reason.trim()) return;
    if (await action.run(() => suspendBrand(brand.brand.id, reason.trim()), null, "Could not suspend")) onDone();
  }
  return (
    <Modal title={`Suspend ${brand.brand.name}`} onClose={onClose}>
      <form className="form" onSubmit={submit}>
        <p>
          Its storefront goes offline and its team loses access at once. Data is kept, and you can reinstate the brand
          at any time. The brand sees this action and your reason in its activity log.
        </p>
        <label className="field">
          <span className="field-label">Reason</span>
          <textarea value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} rows={3} required />
        </label>
        <StatusMessage status={action.status} />
        <div className="platform-dialog-actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button className="danger" disabled={!reason.trim() || action.busy}>Suspend brand</button>
        </div>
      </form>
    </Modal>
  );
}

export function DomainsTab() {
  const [query, setQuery] = useState({ page: 1, status: "pending" });
  const domains = useApi(() => platformDomains({ page: query.page, page_size: 20, status: query.status || undefined }), [query]);

  return (
    <section aria-label="Domains">
      <div className="platform-filters">
        <select aria-label="Domain status" value={query.status} onChange={(e) => setQuery({ page: 1, status: e.target.value })}>
          <option value="pending">Waiting for verification</option>
          <option value="verified">Verified</option>
          <option value="">All</option>
        </select>
      </div>
      {domains.error && <div className="status status-error" role="alert">{domains.error}</div>}
      {domains.loading && !domains.data && <div className="state">Loading domains…</div>}
      {domains.data?.length === 0 && <div className="state">{query.status === "pending" ? "No domains are waiting." : "No domains."}</div>}
      <ul className="platform-list">
        {domains.data?.map((row) => <DomainRow key={row.domain.id} row={row} onChanged={domains.reload} />)}
      </ul>
      <Pagination meta={domains.meta} onPageChange={(page) => setQuery({ ...query, page })} />
    </section>
  );
}

function DomainRow({ row, onChanged }: { row: PlatformDomain; onChanged: () => void }) {
  const action = useAction();
  const [check, setCheck] = useState<DomainCheck | null>(null);
  const verified = !!row.domain.verified_at;
  return (
    <li className="panel platform-row">
      <div className="platform-row-main">
        <strong>{row.domain.domain}</strong>
        <span className="muted">{row.brand_name}{row.store_subdomain ? ` · ${row.store_subdomain}` : ""} · added {new Date(row.domain.created_at).toLocaleDateString("en-IN", { dateStyle: "medium" })}</span>
        {check && !check.verified && (
          <span className="platform-reason">
            {check.problem} Expected <code>{check.expected}</code> at <code>{check.record_name}</code>
            {check.found.length > 0 && <> — found <code>{check.found.join(", ")}</code></>}
          </span>
        )}
      </div>
      <div className="platform-row-badges">
        <span className={`badge ${verified ? "badge-ok" : "badge-warn"}`}>{verified ? "Verified" : "Pending"}</span>
      </div>
      {!verified && (
        <div className="platform-row-actions">
          <button
            type="button"
            disabled={action.busy}
            onClick={async () => {
              const result = await action.run(() => platformCheckDomain(row.domain.id), null, "DNS check failed");
              if (!result) return;
              setCheck(result.data);
              if (result.data.verified) {
                action.setStatus({ type: "success", text: `${row.domain.domain} verified by DNS.` });
                onChanged();
              }
            }}
          >
            Check DNS
          </button>
          <ConfirmButton
            className="primary"
            message={`Verify ${row.domain.domain} without a DNS match? Only do this if you have confirmed ownership another way. The brand will see this in its activity log.`}
            confirmLabel="Verify"
            disabled={action.busy}
            onConfirm={async () => {
              if (await action.run(() => platformVerifyDomain(row.domain.id), `${row.domain.domain} verified.`, "Could not verify")) onChanged();
            }}
          >
            Verify manually
          </ConfirmButton>
        </div>
      )}
      <StatusMessage status={action.status} />
    </li>
  );
}

const JOB_STATUS_LABEL: Record<string, string> = { ok: "OK", failed: "Failed", stale: "Not running", never_ran: "Never ran" };

function when(value: string | null): string {
  return value ? new Date(value).toLocaleString() : "—";
}

/** Dependencies, background jobs and which providers still need credentials. */
export function SystemTab() {
  const health = useApi(() => platformSystem(), []);
  if (health.loading && !health.data) return <div className="state">Loading…</div>;
  if (health.error) return <div className="status status-error" role="alert">{health.error}</div>;
  const h = health.data;
  if (!h) return null;
  const checks: [string, boolean][] = [
    ["Database", h.database],
    ["Redis", h.redis],
    ["Error reporting", h.error_reporting],
    ["Alerts", h.alerts],
  ];
  return (
    <section aria-label="System" className="platform-system">
      <TwoStepCard />
      <p className="muted">
        Environment <strong>{h.environment}</strong>{h.release ? <> · release <strong>{h.release}</strong></> : null}
        {" "}<button type="button" className="btn btn-sm" onClick={() => health.reload()}>Refresh</button>
      </p>
      <ul className="platform-checks">
        {checks.map(([label, okay]) => (
          <li key={label} className={okay ? "ok" : "bad"}>{label}: {okay ? "OK" : label === "Database" || label === "Redis" ? "Unavailable" : "Not set up"}</li>
        ))}
      </ul>
      <h2>Background jobs</h2>
      <div className="table-wrap"><table className="table">
        <thead><tr><th>Job</th><th>Status</th><th>Last run</th><th>Last success</th><th>Problem</th></tr></thead>
        <tbody>
          {h.jobs.map((j) => (
            <tr key={j.name}>
              <td>{j.name}</td>
              <td><span className={`badge badge-${j.status === "ok" ? "ok" : j.status === "never_ran" ? "warn" : "bad"}`}>{JOB_STATUS_LABEL[j.status]}</span></td>
              <td>{when(j.last_run_at)}</td>
              <td>{when(j.last_ok_at)}</td>
              <td>{j.error ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table></div>
      <h2>Providers</h2>
      <div className="table-wrap"><table className="table">
        <thead><tr><th>Provider</th><th>Needed for</th><th>Credentials</th></tr></thead>
        <tbody>
          {h.providers.map((p) => (
            <tr key={p.key}>
              <td>{p.name}</td>
              <td>{p.needed_for}</td>
              <td><span className={`badge badge-${p.configured ? "ok" : "warn"}`}>{p.configured ? "Configured" : "Missing"}</span></td>
            </tr>
          ))}
        </tbody>
      </table></div>
    </section>
  );
}

let plansCache: ReturnType<typeof listPlans> | null = null;
const allPlans = () => (plansCache ??= listPlans().catch((e) => { plansCache = null; throw e; }));

/** Put a brand on a plan by hand (e.g. a deal paid by bank transfer). Audited. */
export function PlanPicker({ brandId, brandName, current, onChanged }: { brandId: string; brandName: string; current: string | null; onChanged: () => void }) {
  const plans = useApi(allPlans, []);
  const action = useAction();
  return (
    <label className="platform-plan">
      <select
        aria-label={`Plan for ${brandName}`}
        value={current ?? ""}
        disabled={action.busy || !plans.data}
        onChange={async (e) => {
          if (await action.run(() => assignPlan(brandId, e.target.value), `${brandName} moved to ${e.target.value}.`, "Could not change plan")) onChanged();
        }}
      >
        {!current && <option value="">No plan</option>}
        {(plans.data ?? []).map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}
      </select>
      {action.status?.type === "error" && <span className="platform-reason">{action.status.text}</span>}
    </label>
  );
}

/**
 * Operator: put any registered template live on a brand, whatever its plan,
 * including templates not yet in the merchant gallery. Publishes the
 * template's preset as a new theme version (the brand can restore older ones).
 */
export function TemplatePicker({ brandId, brandName, current, onChanged }: { brandId: string; brandName: string; current: string; onChanged: () => void }) {
  const templates = useApi(platformTemplates, []);
  const action = useAction();
  const [picked, setPicked] = useState<string | null>(null);
  const name = (key: string) => templates.data?.find((t) => t.key === key)?.name ?? key;
  return (
    <label className="platform-plan">
      <select
        aria-label={`Template for ${brandName}`}
        value={current}
        disabled={action.busy || !templates.data}
        onChange={(e) => setPicked(e.target.value)}
      >
        {!templates.data?.some((t) => t.key === current) && <option value={current}>{current}</option>}
        {(templates.data ?? []).map((t) => (
          <option key={t.key} value={t.key}>{t.name}{t.level && t.level !== t.name ? ` (${t.level})` : ""}{t.in_gallery ? "" : " (not in gallery)"}</option>
        ))}
      </select>
      {action.status?.type === "error" && <span className="platform-reason">{action.status.text}</span>}
      {picked && (
        <Modal title={`Use ${name(picked)} for ${brandName}?`} onClose={() => setPicked(null)}>
          <p>The store switches to the {name(picked)} template's starting layout straight away. Its products, banners and colours stay; the brand can restore the old look from its theme history.</p>
          <div className="toolbar">
            <button type="button" onClick={() => setPicked(null)}>Cancel</button>
            <button
              type="button"
              className="primary"
              disabled={action.busy}
              onClick={async () => {
                const done = await action.run(() => assignTemplate(brandId, picked), `${brandName} now uses ${name(picked)}.`, "Could not assign the template");
                setPicked(null);
                if (done) onChanged();
              }}
            >
              Use {name(picked)}
            </button>
          </div>
        </Modal>
      )}
    </label>
  );
}

const rupees = (paise: number) => String(paise / 100);
const paise = (rupeeText: string) => Math.round(Number(rupeeText || "0") * 100);
const countOrNull = (v: string) => (v.trim() === "" ? null : Math.max(0, Math.round(Number(v))));
const count = (v: string) => Math.max(0, Math.round(Number(v || "0")));

interface TermsForm {
  monthly: string;
  yearly: string;
  setup: string;
  products: string;
  staff: string;
  messages: string;
  orders: string;
  images: string;
  features: Record<string, boolean>;
}

const termsForm = (p: PlanTerms): TermsForm => ({
  monthly: rupees(p.monthly_price),
  yearly: rupees(p.yearly_price),
  setup: rupees(p.setup_fee),
  products: p.product_limit === null ? "" : String(p.product_limit),
  staff: p.staff_limit === null ? "" : String(p.staff_limit),
  messages: String(p.monthly_message_quota),
  orders: p.monthly_order_limit === null || p.monthly_order_limit === undefined ? "" : String(p.monthly_order_limit),
  images: String(p.monthly_ai_images),
  features: p.features,
});

const termsBody = (f: TermsForm): PlanTerms => ({
  monthly_price: paise(f.monthly),
  yearly_price: paise(f.yearly),
  setup_fee: paise(f.setup),
  product_limit: countOrNull(f.products),
  staff_limit: countOrNull(f.staff),
  monthly_message_quota: count(f.messages),
  monthly_order_limit: countOrNull(f.orders),
  monthly_ai_images: count(f.images),
  features: f.features,
});

/** Price, limit and feature fields shared by the plan editor and the Custom quote editor. */
function TermsFields({ id, form, setForm, features }: { id: string; form: TermsForm; setForm: (f: TermsForm) => void; features: FeatureInfo[] }) {
  const field = (key: keyof TermsForm, label: string, mode: "decimal" | "numeric" = "numeric") => (
    <label>
      {label}
      <input
        inputMode={mode}
        aria-label={`${label} (${id})`}
        value={form[key] as string}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      />
    </label>
  );
  return (
    <>
      <div className="platform-plan-grid">
        {field("monthly", "Monthly price ₹", "decimal")}
        {field("yearly", "Yearly price ₹", "decimal")}
        {field("setup", "Setup fee ₹ (once)", "decimal")}
        {field("products", "Products (empty = unlimited)")}
        {field("staff", "Staff logins incl. owner (empty = unlimited)")}
        {field("messages", "WhatsApp/SMS messages a month")}
        {field("orders", "Orders a month (soft, blank = unlimited)")}
        {field("images", "AI try-on images a month")}
      </div>
      <fieldset className="platform-plan-flags">
        <legend>Features</legend>
        {features.map((f) => (
          <label key={f.key} className="check" title={f.description}>
            <input
              type="checkbox"
              checked={!!form.features[f.key]}
              onChange={(e) => setForm({ ...form, features: { ...form.features, [f.key]: e.target.checked } })}
            />{" "}
            {f.label}
          </label>
        ))}
      </fieldset>
    </>
  );
}

/** Plans, platform settings (plan tax) and per-brand Custom quotes. Every change is audited. */
export function PlansTab() {
  const plans = useApi(() => listPlans(), []);
  const features = useApi(() => listPlanFeatures(), []);
  if (plans.error || features.error) return <div className="status status-error" role="alert">{plans.error ?? features.error}</div>;
  if (!plans.data || !features.data) return <div className="state">Loading…</div>;
  return (
    <section aria-label="Plans" className="platform-plans">
      <SettingsEditor />
      <p className="muted">
        Prices are in rupees and final unless a plan tax is set. A new price applies to new subscriptions; brands already
        paying keep their price until they change plan. Custom is never on the public price list: set each Custom brand's
        quote below.
      </p>
      {plans.data.map((p) => <PlanEditor key={p.code} plan={p} features={features.data!} />)}
      <CustomTermsEditor features={features.data} />
    </section>
  );
}

function PlanEditor({ plan, features }: { plan: Plan; features: FeatureInfo[] }) {
  const [name, setName] = useState(plan.name);
  const [flags, setFlags] = useState({ is_active: plan.is_active, is_public: plan.is_public });
  const [terms, setTerms] = useState(termsForm(plan));
  const action = useAction();
  const custom = plan.code === "CUSTOM";
  return (
    <form
      className="panel platform-plan-form"
      aria-label={`Plan ${plan.code}`}
      onSubmit={async (e) => {
        e.preventDefault();
        await action.run(
          () => savePlan(plan.code, { name: name.trim(), ...flags, ...termsBody(terms) }),
          `${name} saved.`,
          "Could not save",
        );
      }}
    >
      <h3>{plan.code}</h3>
      <StatusMessage status={action.status} />
      <div className="platform-plan-grid">
        <label>Name<input aria-label={`Name (${plan.code})`} value={name} onChange={(e) => setName(e.target.value)} /></label>
      </div>
      {custom ? (
        <p className="muted">Custom's own numbers are only a fallback: each Custom brand's quote below is what applies.</p>
      ) : null}
      <TermsFields id={plan.code} form={terms} setForm={setTerms} features={features} />
      <div className="platform-plan-flags">
        <label className="check"><input type="checkbox" checked={flags.is_active} onChange={(e) => setFlags({ ...flags, is_active: e.target.checked })} /> Can be assigned</label>
        <label className="check">
          <input type="checkbox" checked={flags.is_public} disabled={custom} onChange={(e) => setFlags({ ...flags, is_public: e.target.checked })} /> On the public price list
        </label>
      </div>
      <button className="primary" disabled={action.busy}>Save {plan.code}</button>
    </form>
  );
}

function SettingsEditor() {
  const settings = useApi(() => getPlatformSettings(), []);
  if (!settings.data) return settings.error ? <div className="status status-error">{settings.error}</div> : null;
  return <SettingsForm initial={settings.data} />;
}

function SettingsForm({ initial }: { initial: PlatformSettings }) {
  const [form, setForm] = useState({ tax: String(Number(initial.plan_tax_percent)) });
  const action = useAction();
  return (
    <form
      className="panel platform-plan-form"
      aria-label="Platform settings"
      onSubmit={async (e) => {
        e.preventDefault();
        await action.run(
          () => savePlatformSettings({ plan_tax_percent: form.tax.trim() || "0" }),
          "Settings saved.",
          "Could not save",
        );
      }}
    >
      <h3>Tax</h3>
      <StatusMessage status={action.status} />
      <div className="platform-plan-grid">
        <label>Tax on plan prices (%)<input inputMode="decimal" value={form.tax} onChange={(e) => setForm({ ...form, tax: e.target.value })} /></label>
      </div>
      <p className="muted">0% means plan prices are final and receipts show no tax lines. New stores stay private until they are paid for.</p>
      <button className="primary" disabled={action.busy}>Save settings</button>
    </form>
  );
}

const EMPTY_TERMS = (features: FeatureInfo[]): PlanTerms => ({
  monthly_price: 0, yearly_price: 0, setup_fee: 0, product_limit: null, staff_limit: null,
  monthly_message_quota: 0, monthly_order_limit: null, monthly_ai_images: 0, features: Object.fromEntries(features.map((f) => [f.key, true])),
});

/** A Custom brand's own prices, limits and features. Audited; applies at once. */
function CustomTermsEditor({ features }: { features: FeatureInfo[] }) {
  const [search, setSearch] = useState("");
  const [brand, setBrand] = useState<PlatformBrand["brand"] | null>(null);
  const found = useApi(
    () =>
      search.trim().length >= 2
        ? platformBrands({ search: search.trim(), page_size: 8 })
        : Promise.resolve({ success: true, message: "", data: [] as PlatformBrand[], meta: null }),
    [search],
  );
  return (
    <section className="panel platform-plan-form" aria-label="Custom quotes">
      <h3>Custom quotes</h3>
      <label>
        Find a brand
        <input value={search} placeholder="Brand name or address" onChange={(e) => { setSearch(e.target.value); setBrand(null); }} />
      </label>
      {!brand && (found.data ?? []).length > 0 && (
        <ul className="platform-brand-picks">
          {(found.data ?? []).map((b) => (
            <li key={b.brand.id}><button type="button" className="btn" onClick={() => setBrand(b.brand)}>{b.brand.name}</button></li>
          ))}
        </ul>
      )}
      {brand && <CustomTermsForm key={brand.id} brand={brand} features={features} />}
    </section>
  );
}

function CustomTermsForm({ brand, features }: { brand: PlatformBrand["brand"]; features: FeatureInfo[] }) {
  const existing = useApi(() => getCustomTerms(brand.id), [brand.id]);
  if (existing.loading) return <div className="state">Loading…</div>;
  return <CustomTermsFields brand={brand} features={features} initial={existing.data ?? EMPTY_TERMS(features)} />;
}

function CustomTermsFields({ brand, features, initial }: { brand: PlatformBrand["brand"]; features: FeatureInfo[]; initial: PlanTerms }) {
  const [terms, setTerms] = useState(termsForm(initial));
  const [note, setNote] = useState("");
  const action = useAction();
  return (
    <form
      aria-label={`Custom quote for ${brand.name}`}
      onSubmit={async (e) => {
        e.preventDefault();
        await action.run(() => saveCustomTerms(brand.id, { ...termsBody(terms), note: note.trim() || null }), `${brand.name}'s quote saved.`, "Could not save");
      }}
    >
      <p className="muted">Quote for <strong>{brand.name}</strong>. Put the brand on the Custom plan (Brands tab) for it to apply.</p>
      <StatusMessage status={action.status} />
      <TermsFields id={`custom ${brand.name}`} form={terms} setForm={setTerms} features={features} />
      <label>Note (who agreed what, when)<textarea value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} /></label>
      <button className="primary" disabled={action.busy}>Save quote</button>
    </form>
  );
}


const ofAllowance = (used: number, allowance: number | null) =>
  `${used.toLocaleString("en-IN")} / ${allowance === null ? "∞" : allowance.toLocaleString("en-IN")}`;

/** Messages and AI images each brand used this month, against its allowance, plus unused pack credits. */
export function UsageTab() {
  const usage = useApi(() => platformUsage(), []);
  if (usage.error) return <div className="status status-error" role="alert">{usage.error}</div>;
  if (!usage.data) return <div className="state">Loading…</div>;
  return (
    <section aria-label="Usage this month" className="platform-usage">
      <p className="muted">Period {usage.data[0]?.period ?? "this month"}. Packs are used after the monthly allowance and never expire.</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th scope="col">Brand</th><th scope="col">Plan</th><th scope="col">Messages</th><th scope="col">AI images</th><th scope="col">Pack credits (msg / AI)</th></tr>
          </thead>
          <tbody>
            {usage.data.map((u) => (
              <tr key={u.brand_id}>
                <td>{u.brand_name}</td>
                <td>{u.plan ?? "—"}{u.stage ? ` (${u.stage})` : ""}</td>
                <td>{ofAllowance(u.messages_used, u.messages_allowance)}</td>
                <td>{ofAllowance(u.ai_images_used, u.ai_images_allowance)}</td>
                <td>{u.message_pack_credits.toLocaleString("en-IN")} / {u.ai_image_pack_credits.toLocaleString("en-IN")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
