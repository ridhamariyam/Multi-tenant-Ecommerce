import { useState } from "react";
import { addDomain, checkDomain, galleryTemplates, getStore, listDomains, publishStore, removeDomain, updateStore } from "../../api/platform";
import ConfirmButton from "../../components/common/ConfirmButton";
import Field from "../../components/common/Field";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import type { Store, StoreDomain } from "../../types/platform";
import type { Billing } from "../../api/billing";
import { usePlanState } from "../billing/PlanGate";
import "./store.css";

const COLOR = /^#[0-9a-fA-F]{6}$/;
const DOMAIN = /^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;
/** Classic is every plan's template (and Basic's only one); the rest need "Every store template". */
export const CLASSIC = "classic";

/**
 * Whether the brand's plan includes `feature`. Unknown (billing not loaded,
 * staff without billing access, or a brand with no plan) counts as yes: the
 * server is the gate, this only explains it ahead of time.
 */
export function planAllows(billing: Billing | null, feature: string): boolean {
  const plan = billing?.effective_plan;
  return !plan || Boolean(plan.features[feature]);
}

/** The open brand's storefront: name, look, address, publishing and custom domains. */
export default function StoreSection() {
  const store = useApi(getStore, []);
  return (
    <div className="store-page">
      <PageHeader title="Store & branding" subtitle="How your storefront looks and where shoppers find it" />
      {store.error && <div className="status status-error" role="alert">{store.error}</div>}
      {!store.data && !store.error && <div className="state">Loading your store…</div>}
      {store.data && <StoreForms key={store.data.id} initial={store.data} />}
      {store.data && <DomainsPanel target={new URL(store.data.url).hostname} />}
    </div>
  );
}

function StoreForms({ initial }: { initial: Store }) {
  const [store, setStore] = useState(initial);
  return (
    <>
      <PublishPanel store={store} onChange={setStore} />
      <BrandingPanel store={store} onChange={setStore} />
    </>
  );
}

function PublishPanel({ store, onChange }: { store: Store; onChange: (s: Store) => void }) {
  const action = useAction();
  const toggle = async (published: boolean) => {
    const saved = await action.run(
      () => publishStore(published),
      published ? "Your store is live." : "Your store is offline. Shoppers now see a “store not available” page.",
      published ? "Could not publish" : "Could not unpublish",
    );
    if (saved?.data) onChange(saved.data);
  };
  return (
    <section className="panel store-panel" aria-labelledby="publish-title">
      <div className="store-publish">
        <div>
          <h3 id="publish-title">
            Storefront <span className={`badge ${store.published ? "badge-ok" : "badge-warn"}`}>{store.published ? "Live" : "Not published"}</span>
          </h3>
          <p className="muted">
            <a href={store.url} target="_blank" rel="noreferrer">{store.url.replace(/^https?:\/\//, "")} ↗</a>
            {store.published_at && store.published && <> · live since {new Date(store.published_at).toLocaleDateString("en-IN", { dateStyle: "medium" })}</>}
          </p>
          {!store.published && <p className="muted">Only you and your team can preview it until it is published.</p>}
        </div>
        {store.published ? (
          <ConfirmButton
            className="danger"
            message="Take the store offline? Shoppers will see a “store not available” page until you publish it again. Orders already placed are not affected."
            confirmLabel="Unpublish"
            onConfirm={() => toggle(false)}
            disabled={action.busy}
          >
            Unpublish
          </ConfirmButton>
        ) : (
          <button type="button" className="primary" onClick={() => toggle(true)} disabled={action.busy || Boolean(store.publish_blocked)}>
            Publish store
          </button>
        )}
      </div>
      {!store.published && store.publish_blocked && (
        <p className="muted" role="note">{store.publish_blocked}</p>
      )}
      <StatusMessage status={action.status} />
    </section>
  );
}

function BrandingPanel({ store, onChange }: { store: Store; onChange: (s: Store) => void }) {
  const [form, setForm] = useState({
    name: store.name,
    subdomain: store.subdomain,
    theme: store.theme,
    logo_url: store.logo_url ?? "",
    favicon_url: store.favicon_url ?? "",
    primary_color: store.primary_color ?? "",
    secondary_color: store.secondary_color ?? "",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const action = useAction();
  const { billing } = usePlanState();
  const allTemplates = planAllows(billing, "theme_templates_all");
  // The server says which templates this plan may pick (a store keeps its current one after a downgrade).
  const gallery = useApi(galleryTemplates, []);
  const templates = gallery.data ?? [{ key: store.theme, name: store.theme, description: "", current: true, available: true }];
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setForm({ ...form, [key]: e.target.value });

  async function save(e: React.FormEvent) {
    e.preventDefault();
    const local: Record<string, string> = {};
    if (!form.name.trim()) local.name = "Enter the store name.";
    for (const key of ["primary_color", "secondary_color"] as const) {
      if (form[key] && !COLOR.test(form[key])) local[key] = "Use a hex colour like #0D133C.";
    }
    setErrors(local);
    if (Object.keys(local).length) return;
    const saved = await action.run(
      () =>
        updateStore({
          name: form.name.trim(),
          subdomain: form.subdomain.trim(),
          theme: form.theme,
          logo_url: form.logo_url.trim() || null,
          favicon_url: form.favicon_url.trim() || null,
          primary_color: form.primary_color || null,
          secondary_color: form.secondary_color || null,
        }),
      "Saved. The storefront shows the change within a minute.",
      "Could not save",
    );
    if (saved?.data) onChange(saved.data);
  }

  const colour = (key: "primary_color" | "secondary_color", label: string, hint: string) => (
    <Field label={label} hint={hint} error={errors[key]}>
      <span className="store-colour">
        <input type="color" aria-label={`${label} picker`} value={COLOR.test(form[key]) ? form[key] : "#ffffff"} onChange={set(key)} />
        <input value={form[key]} onChange={set(key)} placeholder="#0D133C" maxLength={7} />
      </span>
    </Field>
  );

  return (
    <section className="panel store-panel" aria-labelledby="branding-title">
      <h3 id="branding-title">Branding</h3>
      <form className="form" onSubmit={save} noValidate>
        <div className="form-grid">
          <Field label="Store name" required error={errors.name}>
            <input value={form.name} onChange={set("name")} maxLength={150} />
          </Field>
          <Field label="Store address" hint="Changing it breaks links shoppers saved to the old address.">
            <input value={form.subdomain} onChange={set("subdomain")} maxLength={63} />
          </Field>
          {!store.design_managed && (
          <Field
            label="Template"
            hint={allTemplates ? undefined : store.theme === CLASSIC
              ? "Your plan includes the Default template."
              : "Your store keeps its current template."}
          >
            <select value={form.theme} onChange={set("theme")}>
              {!templates.some((t) => t.key === form.theme) && <option value={form.theme}>{form.theme}</option>}
              {templates.map((t) => (
                <option key={t.key} value={t.key} disabled={!t.available}>
                  {t.name}{t.level && t.level !== t.name ? ` (${t.level})` : ""}{t.description ? ` — ${t.description}` : ""}{t.available ? "" : allTemplates ? " (add it under Plan & billing)" : " (not in your plan)"}
                </option>
              ))}
            </select>
          </Field>
          )}
          {/* A store with the Ecommee team's design: its colours and header logo come from that design. */}
          {!store.design_managed && colour("primary_color", "Primary colour", "Header text, buttons and links.")}
          {!store.design_managed && colour("secondary_color", "Accent colour", "Footer and highlights.")}
          <Field
            label="Logo URL"
            hint={store.design_managed
              ? "Used in order emails and the payment window. The logo on your website is part of your design, managed by the Ecommee team."
              : "An image link (PNG or SVG, transparent background). Leave empty to show the store name."}
            wide
          >
            <input value={form.logo_url} onChange={set("logo_url")} placeholder="https://…" maxLength={2048} />
          </Field>
          <Field label="Favicon URL" hint="Small square icon shown in the browser tab." wide>
            <input value={form.favicon_url} onChange={set("favicon_url")} placeholder="https://…" maxLength={2048} />
          </Field>
        </div>
        {form.logo_url && (
          <div className="store-logo-preview" style={form.primary_color && COLOR.test(form.primary_color) ? { borderColor: form.primary_color } : undefined}>
            <img src={form.logo_url} alt="Logo preview" />
          </div>
        )}
        <StatusMessage status={action.status} />
        <div><button className="primary" disabled={action.busy}>Save branding</button></div>
      </form>
    </section>
  );
}

function DomainsPanel({ target }: { target: string }) {
  const domains = useApi(listDomains, []);
  const { billing } = usePlanState();
  const canAdd = planAllows(billing, "custom_domains");
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const action = useAction();

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const domain = value.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/\/.*$/, "").replace(/\.$/, "");
    if (!DOMAIN.test(domain)) {
      setError("Enter a domain like shop.yourbrand.com.");
      return;
    }
    setError(null);
    const added = await action.run(() => addDomain(domain), "Domain added. Follow the steps below to connect it.", "Could not add the domain");
    if (added) {
      setValue("");
      domains.reload();
    }
  }

  return (
    <section className="panel store-panel" aria-labelledby="domains-title">
      <h3 id="domains-title">Custom domains</h3>
      <p className="muted">Use your own address (for example shop.yourbrand.com) as well as your Ecommee address.</p>
      {canAdd ? (
        <form className="store-domain-add" onSubmit={add} noValidate>
          <Field label="Domain" error={error}>
            <input value={value} onChange={(e) => setValue(e.target.value)} placeholder="shop.yourbrand.com" maxLength={253} inputMode="url" />
          </Field>
          <button className="primary" disabled={action.busy}>Add domain</button>
        </form>
      ) : (
        <div className="store-upgrade" role="note">
          <span>Your own domain isn't included in your plan. Your store stays at your Ecommee address.</span>
        </div>
      )}
      <StatusMessage status={action.status} />
      {domains.error && <div className="status status-error" role="alert">{domains.error}</div>}
      {domains.data && domains.data.length === 0 && <p className="muted">No custom domains yet.</p>}
      <ul className="store-domains">
        {domains.data?.map((d) => (
          <DomainRow key={d.id} domain={d} target={target} onChanged={domains.reload} />
        ))}
      </ul>
    </section>
  );
}

const TWO_LEVEL_SUFFIXES = new Set(["co.in", "net.in", "org.in", "firm.in", "gen.in", "ind.in", "co.uk", "com.au"]);

/** What to type in a registrar's "Host" box: the part before the bare domain ("@" for the bare domain itself). */
export function hostLabel(name: string, domain: string): string {
  const labels = domain.split(".");
  const suffix = TWO_LEVEL_SUFFIXES.has(labels.slice(-2).join(".")) ? 3 : 2;
  const apex = labels.slice(-suffix).join(".");
  if (name === apex) return "@";
  return name.endsWith(`.${apex}`) ? name.slice(0, -(apex.length + 1)) : name;
}

const REGISTRARS: { name: string; steps: string }[] = [
  {
    name: "GoDaddy",
    steps:
      "Sign in, open My Products, and next to your domain choose DNS. Press Add New Record, pick the Type, put the Host in the Name box and the Value in the Value (or Points to) box, then Save.",
  },
  {
    name: "Hostinger",
    steps:
      "Sign in to hPanel, open Domains and choose Manage next to your domain. Open DNS / Nameservers, then DNS records. Pick the Type, fill Name and the value (Target or Points to), then Add Record.",
  },
  {
    name: "BigRock",
    steps:
      "Sign in, open Manage Orders → List/Search Orders and click your domain. Choose DNS Management → Manage DNS. Open the tab for the record type (A, CNAME or TXT), press Add Record, fill the Host name and value, then Add.",
  },
];

interface CheckResult {
  verified: boolean;
  routing_ok: boolean;
  certificate_ready: boolean;
  problem: string | null;
  routing_problem: string | null;
  live_url: string | null;
}

function DomainRow({ domain, target, onChanged }: { domain: StoreDomain; target: string; onChanged: () => void }) {
  const action = useAction();
  const [check, setCheck] = useState<CheckResult | null>(null);
  const verified = !!domain.verified_at;
  const records = domain.records?.length
    ? domain.records
    : [
        { type: "CNAME" as const, name: domain.domain, value: target, purpose: "Points your domain at your store" },
        ...(domain.verification_record
          ? [{ type: "TXT" as const, name: `_ecomme-verify.${domain.domain}`, value: domain.verification_record, purpose: "Proves you own the domain" }]
          : []),
      ];
  const live = check?.live_url ?? null;
  return (
    <li className="store-domain">
      <div className="store-domain-head">
        <strong>{domain.domain}</strong>
        <span className={`badge ${live ? "badge-ok" : verified ? "badge-info" : "badge-warn"}`}>
          {live ? "Live" : verified ? "Verified" : "Waiting for verification"}
        </span>
        {domain.is_primary && <span className="badge badge-info">Primary</span>}
        <ConfirmButton
          className="danger store-domain-remove"
          message={`Remove ${domain.domain}? Shoppers using it will no longer reach your store.`}
          confirmLabel="Remove"
          disabled={action.busy}
          onConfirm={async () => {
            if (await action.run(() => removeDomain(domain.id), null, "Could not remove")) onChanged();
          }}
        >
          Remove
        </ConfirmButton>
      </div>
      <p className="muted">
        Add these records where you bought the domain. Your store keeps working at your Ecommee address the whole time; the
        new address goes live once all three checks below are green.
      </p>
      <div className="store-dns-table-wrap">
        <table className="store-dns-table">
          <thead>
            <tr><th scope="col">Type</th><th scope="col">Host / Name</th><th scope="col">Value</th><th scope="col">Why</th></tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <tr key={`${r.type}-${r.name}-${r.value}`}>
                <td><strong>{r.type}</strong></td>
                <td><code>{hostLabel(r.name, domain.domain)}</code></td>
                <td><code className="store-dns-value">{r.value}</code></td>
                <td>{r.purpose}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="muted">
        Most providers want only the Host part shown above; if yours asks for the full name, use{" "}
        {records.map((r, i) => <span key={r.name + r.type}>{i > 0 && ", "}<code>{r.name}</code></span>)}. Changes can take up
        to 48 hours to appear.
      </p>
      <details className="store-registrars">
        <summary>Where do I add these? (GoDaddy, Hostinger, BigRock)</summary>
        <dl>
          {REGISTRARS.map((r) => (
            <div key={r.name}><dt>{r.name}</dt><dd>{r.steps}</dd></div>
          ))}
        </dl>
      </details>
      <button
        type="button"
        className="store-domain-check"
        disabled={action.busy}
        onClick={async () => {
          const result = await action.run(() => checkDomain(domain.id), null, "Could not check DNS");
          if (!result) return;
          const d = result.data;
          setCheck({
            verified: d.verified,
            routing_ok: !!d.routing_ok,
            certificate_ready: !!d.certificate_ready,
            problem: d.problem,
            routing_problem: d.routing_problem ?? null,
            live_url: d.live_url ?? null,
          });
          if (d.verified && !verified) onChanged();
        }}
      >
        Check now
      </button>
      {check && (
        <ul className="store-domain-checks" aria-label={`Checks for ${domain.domain}`}>
          <li className={check.verified ? "ok" : "todo"}>
            {check.verified ? "✓" : "✗"} Ownership (TXT record){!check.verified && check.problem ? ` — ${check.problem}` : ""}
          </li>
          <li className={check.routing_ok ? "ok" : "todo"}>
            {check.routing_ok ? "✓" : "✗"} Points to your store
            {!check.routing_ok && (check.verified ? (check.routing_problem ? ` — ${check.routing_problem}` : "") : " — checked after ownership")}
          </li>
          <li className={check.certificate_ready ? "ok" : "todo"}>
            {check.certificate_ready ? "✓" : "✗"} Secure (HTTPS) certificate
            {!check.certificate_ready && check.routing_ok ? " — being issued; check again in a few minutes" : ""}
          </li>
          {check.live_url && <li className="ok">Your store is live at <a href={check.live_url} target="_blank" rel="noreferrer">{check.live_url}</a></li>}
        </ul>
      )}
      <StatusMessage status={action.status} />
    </li>
  );
}
