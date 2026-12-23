import { useState } from "react";
import type { FormEvent } from "react";
import { adminLinks, listPeople, listPrices, savePrice, setPerson } from "../../api/clientLinks";
import type { LinkPerson, PriceItem } from "../../api/clientLinks";
import ClientLinks from "./ClientLinks";
import { useData } from "./useData";

/** Super admin: every client link, who else may create them, and the one-time prices. */
export default function ClientLinksTab() {
  const people = useData(listPeople);
  return (
    <section className="sa-page">
      <div className="sa-page-head"><div><h1>Client links</h1></div></div>
      <ClientLinks api={adminLinks} people={people.data ?? []} team />
      <Prices />
      <People people={people} />
    </section>
  );
}

function Prices() {
  const prices = useData(listPrices);
  return (
    <section className="cl" aria-label="One-time prices">
      <h2>One-time prices</h2>
      <p className="muted">The Default design is free. A new price also applies to links that aren't paid yet.</p>
      {prices.error && <div className="status status-error" role="alert">{prices.error}</div>}
      <ul className="cl-list">
        {prices.data?.map((p) => <PriceRow key={p.key} item={p} />)}
      </ul>
    </section>
  );
}

function PriceRow({ item }: { item: PriceItem }) {
  const [amount, setAmount] = useState(String(item.amount / 100));
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(e: FormEvent) {
    e.preventDefault();
    const value = Number(amount);
    if (amount.trim() === "" || !Number.isFinite(value) || value < 0) return setMessage({ ok: false, text: "Enter a price in rupees, like 500." });
    setBusy(true);
    try {
      await savePrice(item.key, Math.round(value * 100));
      setMessage({ ok: true, text: "Saved." });
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : String(err) });
    }
    setBusy(false);
  }

  return (
    <li className="cl-card">
      <strong>{item.name}</strong>
      <form className="cl-price" onSubmit={save} aria-label={item.name}>
        <label>Price (₹)<input inputMode="decimal" value={amount} onChange={(e) => { setAmount(e.target.value); setMessage(null); }} /></label>
        <button type="submit" disabled={busy}>Save</button>
        {message && <span role={message.ok ? "status" : "alert"} className={message.ok ? "cl-ok" : "cl-bad"}>{message.text}</span>}
      </form>
    </li>
  );
}

function People({ people }: { people: { data: LinkPerson[] | null; error: string | null; reload: () => void } }) {
  const [error, setError] = useState<string | null>(null);
  async function toggle(p: LinkPerson, on: boolean) {
    setError(null);
    try {
      await setPerson(p, on);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
    people.reload();
  }
  return (
    <section className="cl" aria-label="Who can create client links">
      <h2>Who else can create client links</h2>
      <p className="muted">Off for everyone until you turn it on. They can't see or change prices here, and see only their own clients.</p>
      {(error ?? people.error) && <div className="status status-error" role="alert">{error ?? people.error}</div>}
      <ul className="cl-list">
        {people.data?.map((p) => (
          <li key={`${p.kind}:${p.id}`} className="cl-card">
            <label className="cl-check">
              <input type="checkbox" checked={p.can_create_links} disabled={!p.active && !p.can_create_links} onChange={(e) => void toggle(p, e.target.checked)} />
              <span><strong>{p.name}</strong> <span className="muted">{p.kind}{p.active ? "" : ", not active"}</span></span>
            </label>
          </li>
        ))}
        {people.data?.length === 0 && <li className="muted">No partners or salespeople yet.</li>}
      </ul>
    </section>
  );
}
