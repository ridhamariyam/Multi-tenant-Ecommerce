import { useState } from "react";
import type { Client } from "../../api/clients";
import { buildPrivately, getPrivateTemplate, lookUpDomainExpiry, platformTemplates, saveDomainExpiry, switchToPrivate } from "../../api/platform";
import ConfirmButton from "../../components/common/ConfirmButton";
import StatusMessage from "../../components/common/StatusMessage";
import { useFlag } from "../../flags/FlagsContext";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

/** A new template for a live store: built where only the private link shows it, then switched. */
export function PrivateTemplateSection({ brandId, name, onSaved }: { brandId: string; name: string; onSaved: () => void }) {
  const current = useApi(() => getPrivateTemplate(brandId), [brandId]);
  const templates = useApi(platformTemplates, []);
  const [pick, setPick] = useState("");
  const action = useAction();
  const building = current.data?.template ?? null;
  const title = (key: string) => templates.data?.find((t) => t.key === key)?.name ?? key;
  const save = async (template: string | null, done: string) => { if (await action.run(() => buildPrivately(brandId, template), done, "Could not save")) current.reload(); };
  return (
    <>
      <h2>New template, built privately</h2>
      <p className="muted">Shoppers keep seeing the live template. Only someone with the private link sees the new one.</p>
      <StatusMessage status={action.status} />
      {building ? (
        <div className="sa-row">
          <strong>{title(building)}</strong>
          {current.data?.preview_url && <a className="btn" href={current.data.preview_url} target="_blank" rel="noreferrer">Open the private link</a>}
          <ConfirmButton className="primary" confirmLabel="Switch now" message={`Put ${title(building)} live on ${name}? Shoppers see it straight away.`} disabled={action.busy}
            onConfirm={async () => { if (await action.run(() => switchToPrivate(brandId), "The new template is live.", "Could not switch")) { current.reload(); onSaved(); } }}>
            Switch to it
          </ConfirmButton>
          <button type="button" disabled={action.busy} onClick={() => void save(null, "Stopped. The live template stays.")}>Stop building</button>
        </div>
      ) : (
        <div className="sa-row">
          <label>Template <select value={pick} onChange={(e) => setPick(e.target.value)}>
            <option value="">Choose…</option>
            {(templates.data ?? []).map((t) => <option key={t.key} value={t.key}>{t.name}{t.level && t.level !== t.name ? ` (${t.level})` : ""}</option>)}
          </select></label>
          <button type="button" disabled={!pick || action.busy} onClick={() => void save(pick, "Ready to preview.")}>Build privately</button>
        </div>
      )}
    </>
  );
}

/** When the client's own domain runs out: looked up, or typed in when the registry doesn't say. */
export function DomainsSection({ client, onSaved }: { client: Client; onSaved: () => void }) {
  const on = useFlag("domain_reminders");
  const action = useAction();
  if (!on || !client.domains?.length) return null;
  const run = async (work: () => Promise<unknown>, done: string) => { if (await action.run(work as () => ReturnType<typeof lookUpDomainExpiry>, done, "Could not save the date")) onSaved(); };
  return (
    <>
      <h2>Own domain</h2>
      <p className="muted">The client renews it with their own domain company. We remind them 30, 7 and 1 days before, and on the day.</p>
      <StatusMessage status={action.status} />
      {client.domains.map((d) => (
        <div key={d.id} className="sa-row">
          <strong>{d.domain}</strong>
          <label>Runs out on <input type="date" defaultValue={d.expires_at?.slice(0, 10) ?? ""} key={d.expires_at ?? "none"} disabled={action.busy}
            onBlur={(e) => { if (e.target.value !== (d.expires_at?.slice(0, 10) ?? "")) void run(() => saveDomainExpiry(d.id, e.target.value || null), "Date saved."); }} /></label>
          <button type="button" disabled={action.busy} onClick={() => void run(() => lookUpDomainExpiry(d.id), "Looked up.")}>Look it up</button>
        </div>
      ))}
    </>
  );
}
