import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { ApiError } from "../../api/client";
import type { Choice, ClientLink, CustomRequest, LinkInput, LinkPerson, LinksApi, LinkStatus, Quote } from "../../api/clientLinks";
import ConfirmButton from "../../components/common/ConfirmButton";
import CustomRequests, { AskForm } from "./CustomRequests";
import PlanIncludes from "./PlanIncludes";
import Total, { rupees } from "./Total";
import { useData } from "./useData";
import "./client-links.css";

const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

const STEPS: { key: LinkStatus; label: string }[] = [
  { key: "sent", label: "Sent" }, { key: "opened", label: "Opened" }, { key: "details", label: "Details added" }, { key: "paid", label: "Paid" },
];
const ORDER: LinkStatus[] = ["not_sent", "sent", "opened", "details", "paid"];

/** Create a client, send them their private link, and see how far each one has got. `team`: may set Custom prices. */
export default function ClientLinks({ api, people, team = false }: { api: LinksApi; people?: LinkPerson[]; team?: boolean }) {
  const links = useData(api.list);
  const [creating, setCreating] = useState(false);
  const [custom, setCustom] = useState<CustomRequest | null>(null);
  const open = (request: CustomRequest | null) => { setCustom(request); setCreating(true); };
  const [error, setError] = useState<string | null>(null);
  const [asked, setAsked] = useState(0); // a new Custom request: load their list again

  async function act(link: ClientLink, action: "sent" | "renew" | "cancel") {
    setError(null);
    try {
      await api.act(link.id, action);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    links.reload();
  }

  return (
    <section className="cl" aria-label="Client links">
      <div className="cl-head">
        <div>
          <h2>Create a client</h2>
          <p className="muted">Make a private link, send it on WhatsApp, and the client adds their own details and pays. A link works for 7 days.</p>
        </div>
        {!creating && <button type="button" className="primary" onClick={() => open(null)}>+ New client</button>}
      </div>
      {creating && <NewClient key={custom?.id ?? "plan"} api={api} people={people} custom={custom} onClose={() => setCreating(false)} onMade={() => { setCreating(false); links.reload(); }} onAsked={() => { setCreating(false); setAsked((n) => n + 1); }} />}
      {(error ?? links.error) && <div className="status status-error" role="alert">{error ?? links.error}</div>}
      {!links.data && !links.error && <p className="muted" aria-live="polite">Loading…</p>}
      {links.data?.length === 0 && !creating && <p className="cl-empty muted">No clients yet. Tap “New client” to make the first link.</p>}
      <ul className="cl-list">
        {links.data?.map((l) => <LinkCard key={l.id} link={l} onAct={(a) => act(l, a)} />)}
      </ul>
      <CustomRequests key={asked} api={api} team={team} onMakeLink={open} />
    </section>
  );
}

function LinkCard({ link: l, onAct }: { link: ClientLink; onAct: (action: "sent" | "renew" | "cancel") => Promise<void> }) {
  const [copied, setCopied] = useState(false);
  const reached = ORDER.indexOf(l.status);
  const active = l.state === "active";
  async function copy() {
    try {
      await navigator.clipboard.writeText(l.url ?? "");
    } catch {
      return;
    }
    setCopied(true);
    if (l.status === "not_sent") await onAct("sent");
  }
  return (
    <li className="cl-card" aria-label={l.shop_name}>
      <div className="cl-card-top">
        <div>
          <strong>{l.shop_name}</strong>
          <span className="muted">{l.client_name} · +{l.whatsapp}</span>
        </div>
        {l.quote && <strong>{rupees(l.quote.total)}</strong>}
      </div>
      <p className="muted">
        {l.quote ? `${l.quote.plan_name}, ${l.quote.billing_period}${l.quote.own_domain ? ", own domain" : ""}` : "The quote behind this link has changed. Cancel it and make a new one."}
        {l.found_by_name && <> · Found by {l.found_by_name}</>}
      </p>
      {l.commission && <p className="cl-note">{l.commission}</p>}
      <ol className="cl-steps" aria-label="Progress">
        {STEPS.map((s) => {
          const done = ORDER.indexOf(s.key) <= reached;
          return <li key={s.key} className={done ? "done" : undefined}>{s.label}{done && <span className="cl-sr"> (done)</span>}</li>;
        })}
      </ol>
      {l.state === "expired" && <p className="cl-warn">This link ran out on {day(l.expires_at)}.{l.renewal_asked_at && " The client asked for a new one."}</p>}
      {l.state === "cancelled" && <p className="cl-warn">This link is cancelled.{l.renewal_asked_at && " The client asked for a new one."}</p>}
      {active && <p className="muted">Works until {day(l.expires_at)}.</p>}
      {l.state !== "paid" && (
        <div className="cl-actions">
          {active && l.whatsapp_url && (
            <a className="cl-whatsapp" href={l.whatsapp_url} target="_blank" rel="noreferrer" onClick={() => { if (l.status === "not_sent") void onAct("sent"); }}>
              Send on WhatsApp
            </a>
          )}
          {active && l.url && <button type="button" onClick={() => void copy()}>{copied ? "Copied" : "Copy link"}</button>}
          <button type="button" className={active ? undefined : "primary"} onClick={() => void onAct("renew")}>{active ? "Give 7 more days" : "Renew for 7 days"}</button>
          {active && (
            <ConfirmButton confirmLabel="Cancel link" message={`Cancel ${l.shop_name}'s link? It stops working at once. You can renew it later.`} onConfirm={() => onAct("cancel")}>
              Cancel link
            </ConfirmButton>
          )}
        </div>
      )}
    </li>
  );
}

const EMPTY = { client_name: "", shop_name: "", whatsapp: "", email: "" };

function NewClient({ api, people, custom, onClose, onMade, onAsked }: { api: LinksApi; people?: LinkPerson[]; custom: CustomRequest | null; onClose: () => void; onMade: () => void; onAsked: () => void }) {
  const options = useData(api.options);
  const [form, setForm] = useState({ ...EMPTY, client_name: custom?.client_name ?? "" });
  const [choice, setChoice] = useState<Choice & { custom_request_id?: string }>(
    custom
      ? { plan_code: "CUSTOM", billing_period: custom.monthly_price === null ? "yearly" : "monthly", level: "default", own_domain: false, custom_request_id: custom.id }
      : { plan_code: "BASIC", billing_period: "monthly", level: "default", own_domain: false },
  );
  const [asking, setAsking] = useState(false); // Custom has no price until the team sets one: ask for it instead of making a link
  const [finder, setFinder] = useState("me");
  const [quote, setQuote] = useState<Quote | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [duplicate, setDuplicate] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let live = true;
    api.quote(choice)
      .then((q) => { if (live) { setQuote(q); setError(null); } })
      .catch((e: unknown) => { if (live) { setQuote(null); setError(e instanceof Error ? e.message : String(e)); } });
    return () => { live = false; };
  }, [api, choice]);

  const text = (key: keyof typeof EMPTY) => ({
    value: form[key],
    onChange: (e: { target: { value: string } }) => { setForm({ ...form, [key]: e.target.value }); setDuplicate([]); },
  });

  async function make(confirmed: boolean) {
    setBusy(true);
    setError(null);
    const [kind, id] = finder.split(":");
    const body: LinkInput = {
      ...choice, client_name: form.client_name.trim(), shop_name: form.shop_name.trim(), whatsapp: form.whatsapp.trim(), email: form.email.trim() || null,
      ...(people && !custom ? { found_by: kind as LinkInput["found_by"], person_id: id ?? null } : {}),
      ...(confirmed ? { confirm_duplicate: true } : {}),
    };
    try {
      await api.create(body);
      onMade();
    } catch (e) {
      const warnings = e instanceof ApiError && e.status === 409 ? e.details.flatMap((d) => d.message ?? []) : [];
      if (warnings.length) setDuplicate(warnings);
      else setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); void make(false); };

  const plan = (
    <label>Plan<select value={asking ? "CUSTOM" : choice.plan_code} onChange={(e) => {
      const code = e.target.value as Choice["plan_code"];
      setAsking(code === "CUSTOM");
      if (code !== "CUSTOM") setChoice({ ...choice, plan_code: code, extras: {} });
    }}>
      <option value="BASIC">Basic</option><option value="PRO">Pro</option><option value="CUSTOM">Custom</option>
    </select></label>
  );

  if (asking) return (
    <section className="cl" aria-label="New Custom client">
      <div className="cl-form">
        <div className="cl-fields">{plan}</div>
        <PlanIncludes plan="CUSTOM" options={options.data} />
        <p className="muted">Tell us what they need. Once the price is ready it shows under Custom requests, and you make their link from there.</p>
      </div>
      <AskForm api={api} client={form.client_name} onClose={onClose} onDone={onAsked} />
    </section>
  );

  return (
    <form className="cl-form" onSubmit={submit} aria-label="New client">
      <div className="cl-fields">
        <label>Client's name<input {...text("client_name")} required maxLength={150} autoComplete="off" /></label>
        <label>Shop name<input {...text("shop_name")} required maxLength={150} autoComplete="off" /></label>
        <label>WhatsApp number<input {...text("whatsapp")} required type="tel" inputMode="tel" minLength={10} maxLength={20} placeholder="98470 12345" autoComplete="off" /></label>
        <label>Email (if you know it)<input {...text("email")} type="email" maxLength={255} autoComplete="off" /></label>
        {!custom && plan}
        <label>Paid<select value={choice.billing_period} onChange={(e) => setChoice({ ...choice, billing_period: e.target.value as Choice["billing_period"] })}>
          {custom?.monthly_price !== null && <option value="monthly">Monthly</option>}
          {custom?.yearly_price !== null && <option value="yearly">Yearly</option>}
        </select></label>
        {people && !custom && (
          <label>Who found this client?<select value={finder} onChange={(e) => setFinder(e.target.value)}>
            <option value="me">Me</option>
            {people.filter((p) => p.active).map((p) => <option key={`${p.kind}:${p.id}`} value={`${p.kind}:${p.id}`}>{p.name} ({p.kind})</option>)}
          </select></label>
        )}
      </div>
      {!custom && <PlanIncludes plan={choice.plan_code} options={options.data} />}
      {custom ? (
        <>
          <p className="muted">Custom quote for {custom.client_name}: {custom.need}</p>
          {custom.included && <p className="cl-lines"><strong>Included:</strong> {custom.included}</p>}
          {custom.not_included && <p className="cl-lines"><strong>Not included:</strong> {custom.not_included}</p>}
        </>
      ) : (
        <fieldset className="cl-templates">
          <legend>Template (paid once)</legend>
          {(options.data?.levels ?? []).map((l) => (
            <label key={l.key} className="cl-template cl-level">
              <input type="radio" name="level" checked={choice.level === l.key} onChange={() => setChoice({ ...choice, level: l.key })} />
              <span><strong>{l.name} · {l.amount ? rupees(l.amount) : "Free"}</strong><span className="muted">{l.description}</span></span>
            </label>
          ))}
        </fieldset>
      )}
      {!custom && (options.data?.extras?.[choice.plan_code] ?? []).length > 0 && (
        <fieldset className="cl-templates">
          <legend>Extras ({rupees(options.data?.extra_price?.[choice.billing_period] ?? 0)} a {choice.billing_period === "yearly" ? "year" : "month"} each{choice.plan_code === "BASIC" ? ", one only on Basic" : ""})</legend>
          {options.data!.extras![choice.plan_code].map((x) => {
            const have = choice.extras?.[x.key] ?? 0;
            const set = (n: number) => setChoice({ ...choice, extras: choice.plan_code === "BASIC" ? (n ? { [x.key]: n } : {}) : { ...choice.extras, [x.key]: n } });
            return (
              <label key={x.key} className="cl-template cl-level">
                {x.most > 1
                  ? <input type="number" min={0} max={x.most} value={have} aria-label={`How many: ${x.name}`} onChange={(e) => set(Math.min(x.most, Math.max(0, Math.trunc(Number(e.target.value)) || 0)))} />
                  : <input type="checkbox" checked={have > 0} onChange={(e) => set(e.target.checked ? 1 : 0)} />}
                <span><strong>{x.name}</strong><span className="muted">{x.description}</span></span>
              </label>
            );
          })}
        </fieldset>
      )}
      <label className="cl-check"><input type="checkbox" checked={choice.own_domain} onChange={(e) => setChoice({ ...choice, own_domain: e.target.checked })} /> Connect their own domain (they buy and renew the domain themselves)</label>
      {quote && <Total quote={quote} />}
      {error && <div className="status status-error" role="alert">{error}</div>}
      {duplicate.length > 0 && (
        <div className="cl-warn" role="alert">
          {duplicate.map((d) => <p key={d}>{d}</p>)}
          <button type="button" disabled={busy} onClick={() => void make(true)}>Make the link anyway</button>
        </div>
      )}
      <div className="cl-actions">
        <button type="submit" className="primary" disabled={busy || !quote}>{busy ? "Making the link…" : "Make the link"}</button>
        <button type="button" onClick={onClose}>Close</button>
      </div>
    </form>
  );
}
