import { useState } from "react";
import { requestDomain } from "../../api/lifecycle";
import { listDomains } from "../../api/platform";
import Field from "../../components/common/Field";
import PageHeader from "../../components/common/PageHeader";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

const day = (iso: string) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "Asia/Kolkata" });

/** The domains already on the store, and when each runs out. */
function MyDomains() {
  const domains = useApi(listDomains, []);
  const rows = (domains.data ?? []).filter((d) => d.verified_at);
  if (!rows.length) return null;
  return (
    <section className="panel" aria-labelledby="my-domains">
      <h3 id="my-domains">Your domain</h3>
      <ul className="own-domains">
        {rows.map((d) => <li key={d.id}><strong>{d.domain}</strong>{d.expires_at && <span> Runs out on {day(d.expires_at)}. Renew it with the company you bought it from.</span>}</li>)}
      </ul>
    </section>
  );
}

/** Pro, or Basic once it has paid to connect one: ask the Ecommee team to put the store on the merchant's own domain (Hostinger DNS + Railway). */
export default function OwnDomain() {
  const [domain, setDomain] = useState("");
  const [note, setNote] = useState("");
  const [sent, setSent] = useState<string | null>(null);
  const action = useAction();
  return (
    <div>
      <PageHeader title="Your own domain" subtitle="Use your own web address. We set it up for you." />
      <MyDomains />
      <section className="panel" aria-labelledby="domain-title">
        <h3 id="domain-title">Request your domain</h3>
        <p className="muted">You buy the domain in your own name and pay the domain company for it, including every renewal.</p>
        <StatusMessage status={action.status} />
        {sent ? (
          <p>Thanks. We&apos;ve got your request for <strong>{sent}</strong> and will message you on WhatsApp when it&apos;s live.</p>
        ) : (
          <form
            className="form"
            onSubmit={async (e) => {
              e.preventDefault();
              const result = await action.run(() => requestDomain(domain.trim(), note.trim()), "Request sent", "Could not send the request");
              if (result?.data) setSent(result.data.domain);
            }}
          >
            <Field label="Domain" hint="The address you own or want, like yourshop.in. Tell us if you still need to buy it.">
              <input value={domain} onChange={(e) => setDomain(e.target.value)} required maxLength={253} placeholder="yourshop.in" />
            </Field>
            <Field label="Anything we should know? (optional)">
              <textarea value={note} onChange={(e) => setNote(e.target.value)} maxLength={1000} rows={3} />
            </Field>
            <button className="primary" disabled={action.busy}>Send request</button>
          </form>
        )}
      </section>
    </div>
  );
}
