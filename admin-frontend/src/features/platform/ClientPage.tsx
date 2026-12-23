import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { listPlanFeatures } from "../../api/billing";
import {
  clientChangeRequests,
  getClient,
  listSalespeople,
  makeClientLive,
  pauseClient,
  saveClientRazorpay,
  saveLatePayment,
  saveOverrides,
  startBuilding,
  unpauseClient,
  updateChangeRequest,
  updateSetup,
} from "../../api/clients";
import BuildDays from "../lifecycle/BuildDays";
import "../lifecycle/lifecycle.css";
import type { Client, SetupUpdate } from "../../api/clients";
import type { Stage } from "../../api/lifecycle";
import { platformBrands, reinstateBrand } from "../../api/platform";
import ConfirmButton from "../../components/common/ConfirmButton";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useFlag } from "../../flags/FlagsContext";
import { useApi } from "../../hooks/useApi";
import type { PlatformBrand } from "../../types/platform";
import { clientStatus, day, daysToPay } from "./ClientsTab";
import { DomainsSection, PrivateTemplateSection } from "./ClientStoreTools";
import DeleteClient from "./DeleteClient";
import EmailsList from "./EmailsList";
import MakeLiveButton from "./MakeLiveButton";
import { PlanPicker, RecordPaymentDialog, SuspendDialog, TemplatePicker } from "./PlatformConsole";

const STAGES: { key: Stage; label: string }[] = [
  { key: "REGISTERED", label: "Registered" },
  { key: "SETUP_FEE_PAID", label: "Setup fee paid" },
  { key: "IN_SETUP", label: "In setup" },
  { key: "REVIEW", label: "Review" },
  { key: "FIRST_PAYMENT", label: "First payment" },
  { key: "LIVE", label: "Live" },
];
const rupees = (paise: number | null) => (paise === null ? "" : `₹${(paise / 100).toLocaleString("en-IN")}`);
const paise = (text: string) => Math.round(Number(text || "0") * 100);
const waLink = (phone: string) => `https://wa.me/${phone.replace(/\D/g, "").replace(/^(\d{10})$/, "91$1")}`;

type Section = "setup" | "billing" | "store" | "razorpay" | "requests" | "emails";
const SECTIONS: { key: Section; label: string }[] = [
  { key: "setup", label: "Setup" },
  { key: "billing", label: "Plan & payments" },
  { key: "store", label: "Store" },
  { key: "razorpay", label: "Razorpay" },
  { key: "requests", label: "Requests" },
  { key: "emails", label: "Emails" },
];

/** One client on its own page: who they are, where they stand, and every action for them. */
export default function ClientPage() {
  const { id = "" } = useParams();
  const client = useApi(() => getClient(id), [id]);
  // Plan, template, suspend and payments work on the brand record (same id as the client).
  const brand = useApi(async () => {
    const c = client.data;
    if (!c) return { success: true, message: "", meta: null, data: null as PlatformBrand | null };
    const res = await platformBrands({ search: c.slug, page_size: 50 });
    return { ...res, data: res.data.find((b) => b.brand.id === c.tenant_id) ?? null };
  }, [client.data?.tenant_id]);
  const [section, setSection] = useState<Section>("setup");
  const [paying, setPaying] = useState(false);
  const [suspending, setSuspending] = useState(false);
  const action = useAction();

  if (client.error) return <div className="sa-page"><BackLink /><div className="status status-error" role="alert">{client.error}</div></div>;
  if (!client.data) return <div className="state">Loading client…</div>;
  const c = client.data;
  const b = brand.data ?? null;
  const status = clientStatus(c);
  const due = daysToPay(c);
  const suspended = !!b && b.brand.status !== "ACTIVE";
  const refresh = () => { client.reload(); brand.reload(); };

  return (
    <section className="sa-page" aria-label={c.name}>
      <BackLink />
      <header className="sa-client-head panel">
        <span className="sa-avatar sa-avatar-lg" aria-hidden="true">{c.name.trim().charAt(0).toUpperCase()}</span>
        <div className="sa-client-head-main">
          <h1>{c.name}</h1>
          <div className="sa-client-head-pills">
            <span className={`sa-pill sa-pill-${suspended ? "bad" : status.tone}`}>{suspended && !c.closed_at ? "Suspended" : status.label}</span>
            <span className="sa-pill sa-pill-info">{c.plan_name ?? "No plan"}{c.billing_period ? ` · ${c.billing_period}` : ""}</span>
          </div>
          {b?.store && <a href={b.store.url} target="_blank" rel="noreferrer" className="sa-store-link">{b.store.url.replace(/^https?:\/\//, "")} ↗</a>}
        </div>
        <div className="sa-contact">
          {c.owner_phone && <a className="btn sa-wa" href={waLink(c.owner_phone)} target="_blank" rel="noreferrer">WhatsApp</a>}
          {c.owner_phone && <a className="btn" href={`tel:${c.owner_phone}`}>Call</a>}
          {c.owner_email && <a className="btn" href={`mailto:${c.owner_email}`}>Email</a>}
        </div>
      </header>

      <dl className="sa-facts">
        <div className="panel"><dt>Owner</dt><dd>{c.owner_name || "—"}<small>{c.owner_email}{c.owner_phone ? ` · ${c.owner_phone}` : ""}</small></dd></div>
        <div className="panel"><dt>Next payment</dt><dd>{c.billing_exempt ? "Never (demo)" : c.closed_at ? "None (closed)" : c.in_setup ? "After review" : day(c.next_payment_at)}{due !== null && !c.billing_exempt && !c.closed_at && <small className={due <= 3 ? "sa-due-soon" : undefined}>{due < 0 ? `${-due} days overdue` : `in ${due} days`}</small>}</dd></div>
        <div className="panel"><dt>Shoppers pay by</dt><dd>{c.razorpay_connected ? "Razorpay connected" : "No Razorpay yet"}</dd></div>
        <div className="panel"><dt>To do</dt><dd>{c.open_notifications > 0 ? `${c.open_notifications} open` : "Nothing"}<small>{c.created_at ? `Client since ${day(c.created_at)}` : ""}</small></dd></div>
      </dl>

      <StatusMessage status={action.status} />

      <div className="tabs sa-tabs" role="tablist" aria-label="Manage">
        {SECTIONS.map((s) => (
          <button key={s.key} type="button" role="tab" aria-selected={section === s.key} className={section === s.key ? "active" : ""} onClick={() => setSection(s.key)}>{s.label}</button>
        ))}
      </div>

      <div className="panel sa-section">
        {section === "setup" && <SetupSection client={c} onSaved={refresh} />}
        {section === "billing" && (
          <div className="sa-stack">
            <h2>Plan</h2>
            {b ? <PlanPicker brandId={b.brand.id} brandName={c.name} current={b.plan_code ?? null} onChanged={refresh} /> : <p className="muted">Loading…</p>}
            <p className="muted">Status: {c.subscription_status ?? "—"} · billed {c.billing_provider === "manual" || c.billing_provider === "offline" ? "by hand (UPI / bank)" : c.billing_provider ?? "—"}.</p>
            {!!c.addons?.length && <p>Also has: {c.addons.map((a) => `${a.name}${a.quantity > 1 ? ` x ${a.quantity}` : ""}${a.until ? ` (until ${day(a.until)})` : ""}`).join(", ")}.</p>}
            <h2>Money received outside checkout</h2>
            <p className="muted">Got a UPI or bank payment from this client? Record it here: it extends their plan and sends a receipt.</p>
            <div><button type="button" className="primary" disabled={!b?.plan_code} onClick={() => setPaying(true)}>Record a payment</button></div>
            <LatePaymentSection client={c} onSaved={refresh} />
            <SwitchesSection client={c} onSaved={refresh} />
          </div>
        )}
        {section === "store" && (
          <div className="sa-stack">
            <h2>Look</h2>
            {b?.store ? <TemplatePicker brandId={b.brand.id} brandName={c.name} current={b.store.theme} onChanged={refresh} /> : <p className="muted">No store yet.</p>}
            {b?.store && <PrivateTemplateSection brandId={b.brand.id} name={c.name} onSaved={refresh} />}
            <DomainsSection client={c} onSaved={refresh} />
            <PauseSection client={c} onSaved={refresh} />
            <h2>{c.closed_at ? "Closed client" : "Suspend the whole account"}</h2>
            {c.closed_at ? <p className="muted">Closed on {day(c.closed_at)}. Reopen it at the bottom of this page.</p> : suspended ? (
              <>
                <p>Suspended{b?.suspension_reason ? `: ${b.suspension_reason}` : ""}. The store and dashboard are closed.</p>
                <div>
                  <ConfirmButton className="primary" message={`Reinstate ${c.name}? Its store and team regain access immediately.`} confirmLabel="Reinstate" disabled={action.busy}
                    onConfirm={async () => { if (await action.run(() => reinstateBrand(c.tenant_id), `${c.name} reinstated.`, "Could not reinstate")) refresh(); }}>
                    Reinstate
                  </ConfirmButton>
                </div>
              </>
            ) : (
              <>
                <p className="muted">For fraud or abuse only: closes the store <em>and</em> the client&apos;s dashboard. For a missed payment, use Pause above.</p>
                <div><button type="button" className="danger" disabled={!b} onClick={() => setSuspending(true)}>Suspend account</button></div>
              </>
            )}
          </div>
        )}
        {section === "razorpay" && <RazorpaySection client={c} onSaved={refresh} />}
        {section === "requests" && <RequestsSection client={c} />}
        {section === "emails" && (
          <div className="sa-stack">
            <h2>Emails to {c.name}</h2>
            <p className="muted">What we emailed this client, newest first. Delivery details are in Resend (Emails).</p>
            <EmailsList tenantId={c.tenant_id} />
          </div>
        )}
      </div>

      <DeleteClient client={c} onChanged={refresh} />

      {paying && b && (
        <RecordPaymentDialog brand={b} onClose={() => setPaying(false)} onDone={(text) => { setPaying(false); action.setStatus({ type: "success", text }); refresh(); }} />
      )}
      {suspending && b && <SuspendDialog brand={b} onClose={() => setSuspending(false)} onDone={() => { setSuspending(false); refresh(); }} />}
    </section>
  );
}

function BackLink() {
  return <Link to="/clients" className="sa-back">‹ All clients</Link>;
}

function SetupSection({ client, onSaved }: { client: Client; onSaved: () => void }) {
  const action = useAction();
  const people = useApi(() => listSalespeople(), []);
  const [form, setForm] = useState({
    stage: client.setup.stage,
    deadline: client.setup.setup_deadline ?? "",
    free: String(client.setup.free_revisions),
    used: String(client.setup.revisions_used),
    build: client.setup.build_price === null ? "" : String(client.setup.build_price / 100),
    salesperson: client.salesperson_id ?? "",
    commission: client.commission_amount === null ? "" : String(client.commission_amount / 100),
  });
  const at = STAGES.findIndex((s) => s.key === client.setup.stage);
  const [invite, setInvite] = useState<string | null>(null);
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
    const toReview = form.stage === "REVIEW" && client.setup.stage !== "REVIEW";
    const done = toReview && client.owner_email
      ? `Saved. We emailed ${client.owner_email}: their store is ready to review and how to sign in.`
      : "Saved.";
    const saved = await action.run(() => updateSetup(client.tenant_id, body), done, "Could not save");
    if (saved) {
      setInvite(saved.data?.set_password_link ?? null);
      onSaved();
    }
  };
  return (
    <div className="sa-stack">
      <h2>Where they are</h2>
      <ol className="sa-steps" aria-label="Setup progress">
        {STAGES.map((s, i) => (
          <li key={s.key} className={i < at ? "done" : i === at ? "current" : undefined}>
            <span className="sa-step-dot" aria-hidden="true">{i < at ? "✓" : i + 1}</span>{s.label}
          </li>
        ))}
      </ol>
      <BuildPanel client={client} onSaved={onSaved} />
      {(client.preview_url || client.setup.stage !== "LIVE") && (
        <div className="sa-row">
          {client.preview_url && <a className="btn" href={client.preview_url} target="_blank" rel="noreferrer">Preview the store ↗</a>}
          {client.setup.stage !== "LIVE" && (
            <MakeLiveButton action={action} run={(confirmUnpaid) => makeClientLive(client.tenant_id, confirmUnpaid)} onDone={(c) => { setForm((f) => ({ ...f, stage: c.setup.stage })); onSaved(); }} />
          )}
        </div>
      )}
      <p className="muted"><strong>Make live</strong> opens the store, starts the paid month, moves the stage to Live and emails the owner.</p>
      <p className="muted">Moving to <strong>Review</strong> emails the client that their store is ready. If their first month isn't paid yet, they can pay it from their dashboard.</p>
      <StatusMessage status={action.status} />
      {invite && <InviteLink link={invite} client={client} />}
      <div className="platform-plan-grid">
        <label>Stage
          <select value={form.stage} onChange={(e) => setForm({ ...form, stage: e.target.value as Stage })}>
            {STAGES.filter((s) => s.key !== "LIVE" || client.setup.stage === "LIVE").map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
        </label>
        <label>Setup deadline<input type="date" value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} /></label>
        <label>Free revisions<input inputMode="numeric" value={form.free} onChange={(e) => setForm({ ...form, free: e.target.value })} /></label>
        <label>Revisions used<input inputMode="numeric" value={form.used} onChange={(e) => setForm({ ...form, used: e.target.value })} /></label>
        <label>Build price (₹, Custom only)<input inputMode="decimal" value={form.build} onChange={(e) => setForm({ ...form, build: e.target.value })} /></label>
        <label>Brought by
          <select value={form.salesperson} onChange={(e) => setForm({ ...form, salesperson: e.target.value })}>
            <option value="">Nobody</option>
            {(people.data ?? []).filter((p) => p.is_active || p.id === form.salesperson).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          </select>
        </label>
        <label>Commission per payment (₹, blank = default)<input inputMode="decimal" value={form.commission} onChange={(e) => setForm({ ...form, commission: e.target.value })} /></label>
      </div>
      <div><button className="primary" disabled={action.busy} onClick={save}>Save setup</button></div>
    </div>
  );
}

/** From a client link: ready to build, the days, what they chose and accepted, and what is still to pay. */
function BuildPanel({ client, onSaved }: { client: Client; onSaved: () => void }) {
  const action = useAction();
  const plan = client.setup.timeline;
  const link = client.from_link;
  if (!plan && !link && !client.build_balance) return null;
  return (
    <div className="panel sa-stack" role="region" aria-label="Build">
      {plan?.ready_to_build && (
        <div className="sa-row">
          <strong>Ready to build</strong>
          <button type="button" className="primary" disabled={action.busy} onClick={async () => { if (await action.run(() => startBuilding(client.tenant_id), "Saved.", "Could not save")) onSaved(); }}>We&apos;ve started</button>
        </div>
      )}
      <StatusMessage status={action.status} />
      {plan && <BuildDays plan={plan} />}
      {plan?.waiting_for_client && <p>Waiting for the client to answer the preview.</p>}
      {plan?.approved && <p>The client approved the preview.</p>}
      {!!client.build_balance && <p><strong>{rupees(client.build_balance)}</strong> of the build price must be paid before this store can go live.</p>}
      {link && (
        <p className="muted">
          From a client link. Design: {link.level}{link.own_domain ? ", own domain" : ""}. Found by {link.found_by}.
          {link.commission && <> <strong>{link.commission}.</strong></>}
          {link.accepted_at && ` Accepted the policies on ${new Date(link.accepted_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}${link.accepted_policies ? ` (${Object.entries(link.accepted_policies).map(([k, v]) => `${k} ${v}`).join(", ")})` : ""}.`}
        </p>
      )}
    </div>
  );
}

/** The emailed sign-in link, for WhatsApp too (emails may be slow, or not set up yet). */
function InviteLink({ link, client }: { link: string; client: Client }) {
  const [copied, setCopied] = useState(false);
  const text = [
    `Hi ${client.owner_name || ""}, your store ${client.name} is ready for your review.`,
    `Dashboard: ${link.split("/reset-password")[0]}/signin`,
    `Sign in with ${client.owner_email}. Choose your password here (works once, for 7 days): ${link}`,
    "You can change it later under Profile. Have a look at your store and tell us if anything needs changing.",
  ].join("\n");
  return (
    <div className="panel sa-invite" role="region" aria-label="Sign-in link">
      <p><strong>Sign-in link for {client.owner_name || client.owner_email}</strong> <span className="muted">(also in the email; works once, for 7 days)</span></p>
      <input readOnly value={link} aria-label="Set-password link" onFocus={(e) => e.target.select()} />
      <div className="sa-row">
        <button type="button" className="btn" onClick={async () => { try { await navigator.clipboard.writeText(text); setCopied(true); } catch { setCopied(false); } }}>{copied ? "Copied" : "Copy message"}</button>
        {client.owner_phone && <a className="btn sa-wa" href={`${waLink(client.owner_phone)}?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer">Send on WhatsApp</a>}
      </div>
    </div>
  );
}

/** What happens when a payment is late: the pause date, extra days, or never pausing by itself. */
function LatePaymentSection({ client, onSaved }: { client: Client; onSaved: () => void }) {
  const action = useAction();
  const [days, setDays] = useState("");
  const count = Number(days);
  if (client.billing_exempt) return null;
  return (
    <>
      <h2>If they pay late</h2>
      <StatusMessage status={action.status} />
      <p className="muted">
        {client.pause_on
          ? `If nothing is paid, the store pauses by itself on ${day(client.pause_on)}.`
          : "This store doesn't pause by itself. You're told in the Inbox when a payment is missed."}
      </p>
      {client.pause_on && (
        <form className="sa-row" onSubmit={async (e) => {
          e.preventDefault();
          if (await action.run(() => saveLatePayment(client.tenant_id, { extra_days: count }), "Extra days given.", "Could not give extra days")) { setDays(""); onSaved(); }
        }}>
          <label>Extra days<input inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} /></label>
          <button className="btn" disabled={action.busy || !Number.isInteger(count) || count < 1 || count > 60}>Give extra days</button>
        </form>
      )}
      <label className="checkbox">
        <input type="checkbox" checked={!!client.never_auto_pause} disabled={action.busy} onChange={async (e) => {
          if (await action.run(() => saveLatePayment(client.tenant_id, { never_auto_pause: e.target.checked }), "Saved.", "Could not save")) onSaved();
        }} />
        Never pause this store automatically (we get an Inbox item and an email instead)
      </label>
    </>
  );
}

function PauseSection({ client, onSaved }: { client: Client; onSaved: () => void }) {
  const action = useAction();
  const [reason, setReason] = useState("");
  return (
    <>
      <h2>Pause the store</h2>
      <StatusMessage status={action.status} />
      {client.billing_exempt ? (
        <p className="muted">Demo store: never paused.</p>
      ) : client.paused_by_team ? (
        <p>
          Paused{client.paused_reason ? `: ${client.paused_reason}` : ""}.{" "}
          <button className="btn" disabled={action.busy} onClick={async () => {
            if (await action.run(() => unpauseClient(client.tenant_id), "Store unpaused.", "Could not unpause")) onSaved();
          }}>Unpause</button>
        </p>
      ) : (
        <form className="form" onSubmit={async (e) => {
          e.preventDefault();
          if (await action.run(() => pauseClient(client.tenant_id, reason.trim()), "Store paused. Shoppers see 'temporarily unavailable'.", "Could not pause")) onSaved();
        }}>
          <label>Reason (only the team sees it)<input value={reason} onChange={(e) => setReason(e.target.value)} required maxLength={300} placeholder="December payment missed" /></label>
          <p className="muted">Only the storefront closes. The client&apos;s dashboard keeps working and shows how to pay.</p>
          <div><button className="btn" disabled={action.busy}>Pause storefront</button></div>
        </form>
      )}
    </>
  );
}

function SwitchesSection({ client, onSaved }: { client: Client; onSaved: () => void }) {
  const action = useAction();
  const features = useApi(() => listPlanFeatures(), []);
  const [overrides, setOverrides] = useState<Record<string, boolean>>(client.feature_overrides);
  const [exempt, setExempt] = useState(client.billing_exempt);
  const whatsappOrders = useFlag("whatsapp_orders");
  const extras = (features.data ?? []).filter((f) => f.group === "extra");
  const switches = [
    ...extras.map((f) => ({ key: f.key, label: f.label })),
    // Ordering on WhatsApp is switched off for every client for now (platform flag whatsapp_orders).
    ...(whatsappOrders ? [{ key: "whatsapp_order_button", label: "Order on WhatsApp button" }] : []),
    { key: "powered_by_footer", label: "“Powered by Ecommee” footer" },
  ];
  return (
    <details className="sa-advanced">
      <summary>Extra features and exemptions</summary>
      <StatusMessage status={action.status} />
      <label className="checkbox"><input type="checkbox" checked={exempt} onChange={(e) => setExempt(e.target.checked)} /> Never bill or pause this store (demo store)</label>
      <p className="muted">“Plan” follows the client&apos;s plan. Turn a feature On or Off only for this client.</p>
      <div className="sa-switches">
        {switches.map((f) => (
          <label key={f.key}>
            <span>{f.label}</span>
            <select value={f.key in overrides ? (overrides[f.key] ? "on" : "off") : "plan"} aria-label={f.label}
              onChange={(e) => {
                const next = { ...overrides };
                if (e.target.value === "plan") delete next[f.key];
                else next[f.key] = e.target.value === "on";
                setOverrides(next);
              }}>
              <option value="plan">Plan</option><option value="on">On</option><option value="off">Off</option>
            </select>
          </label>
        ))}
      </div>
      <div><button className="btn" disabled={action.busy} onClick={async () => {
        if (await action.run(() => saveOverrides(client.tenant_id, { billing_exempt: exempt, feature_overrides: overrides }), "Saved.", "Could not save")) onSaved();
      }}>Save</button></div>
    </details>
  );
}

function RazorpaySection({ client, onSaved }: { client: Client; onSaved: () => void }) {
  const action = useAction();
  const [keys, setKeys] = useState({ key_id: "", key_secret: "", webhook_secret: "" });
  return (
    <form className="form sa-stack" onSubmit={async (e) => {
      e.preventDefault();
      const done = await action.run(
        () => saveClientRazorpay(client.tenant_id, { key_id: keys.key_id.trim(), key_secret: keys.key_secret || null, webhook_secret: keys.webhook_secret || null, is_enabled: true }),
        null,
        "Could not connect Razorpay",
      );
      if (done?.data) {
        setKeys({ key_id: "", key_secret: "", webhook_secret: "" });
        action.setStatus({ type: "success", text: `Razorpay connected. Webhook URL for the client's Razorpay dashboard: ${done.data.webhook_url}` });
        onSaved();
      }
    }}>
      <h2>Razorpay {client.razorpay_connected ? <span className="sa-pill sa-pill-ok">Connected</span> : <span className="sa-pill sa-pill-warn">Not connected</span>}</h2>
      <p className="muted">Shoppers&apos; money goes straight to the client&apos;s own Razorpay account. The client can also do this themselves under Payments → Online payments.</p>
      <StatusMessage status={action.status} />
      <div className="platform-plan-grid">
        <label>Key Id<input value={keys.key_id} onChange={(e) => setKeys({ ...keys, key_id: e.target.value })} required placeholder="rzp_live_…" autoComplete="off" /></label>
        <label>Key Secret<input type="password" value={keys.key_secret} onChange={(e) => setKeys({ ...keys, key_secret: e.target.value })} autoComplete="new-password" /></label>
        <label>Webhook secret<input type="password" value={keys.webhook_secret} onChange={(e) => setKeys({ ...keys, webhook_secret: e.target.value })} autoComplete="new-password" /></label>
      </div>
      <div><button className="primary" disabled={action.busy}>{client.razorpay_connected ? "Replace keys" : "Connect Razorpay"}</button></div>
      <p className="muted">Keys are checked with Razorpay, stored encrypted and never shown again.</p>
    </form>
  );
}

function RequestsSection({ client }: { client: Client }) {
  const action = useAction();
  const changes = useApi(() => clientChangeRequests(client.tenant_id), [client.tenant_id]);
  return (
    <div className="sa-stack">
      <h2>Change requests</h2>
      <p className="muted">Changes the client asked for. Free revisions used: {client.setup.revisions_used} of {client.setup.free_revisions}.</p>
      <StatusMessage status={action.status} />
      {changes.data && changes.data.length === 0 && <p className="muted">None yet.</p>}
      {changes.data && changes.data.length > 0 && (
        <ul className="sa-requests">
          {changes.data.map((r) => (
            <li key={r.id} className="panel">
              <p>{r.description}</p>
              <p className="muted">{r.charged ? `Charged${r.quote_amount !== null ? ` ${rupees(r.quote_amount)}` : ", needs a quote"}` : "Free revision"} · {r.status === "OPEN" ? "Open" : r.status === "DONE" ? "Done" : r.status}</p>
              {r.status === "OPEN" && (
                <div className="sa-row">
                  {r.charged && (
                    <QuoteInput onSave={async (amount) => {
                      await action.run(() => updateChangeRequest(r.id, { quote_amount: paise(amount) }), "Quote saved.", "Could not save");
                      changes.reload();
                    }} />
                  )}
                  <button type="button" className="btn" onClick={async () => {
                    await action.run(() => updateChangeRequest(r.id, { status: "DONE" }), "Marked done.", "Could not save");
                    changes.reload();
                  }}>Mark done</button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function QuoteInput({ onSave }: { onSave: (rupeeText: string) => void }) {
  const [amount, setAmount] = useState("");
  return (
    <span className="sa-row">
      <input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="Quote ₹" aria-label="Quote in rupees" size={8} />
      <button type="button" className="btn" disabled={!amount} onClick={() => onSave(amount)}>Set quote</button>
    </span>
  );
}
