import { useState } from "react";
import type { FormEvent } from "react";
import { replyToRequest, setQuote } from "../../api/clientLinks";
import type { CustomRequest, LinksApi } from "../../api/clientLinks";
import { rupees } from "./Total";
import { useData } from "./useData";

const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
const STATE: Record<CustomRequest["state"], string> = {
  asked: "Waiting for a price", question: "Question to answer", quoted: "Price ready", expired: "Price ran out", declined: "Declined",
};
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** Work that isn't in a plan: ask Ecommee for a price, then make a client link from it. Only the team sets the amounts. */
export default function CustomRequests({ api, team, onMakeLink }: { api: LinksApi; team: boolean; onMakeLink: (r: CustomRequest) => void }) {
  const rows = useData(api.requests);
  const [asking, setAsking] = useState(false);
  return (
    <section className="cl" aria-label="Custom requests">
      <div className="cl-head">
        <div>
          <h2>Custom requests</h2>
          <p className="muted">{team ? "Set a price, ask a question or decline. A price is valid for 15 days." : "The client needs something that isn't in a plan? Ask us for a price. It is valid for 15 days."}</p>
        </div>
        {!asking && <button type="button" onClick={() => setAsking(true)}>{team ? "+ New request" : "Ask for a price"}</button>}
      </div>
      {asking && <AskForm api={api} onClose={() => setAsking(false)} onDone={() => { setAsking(false); rows.reload(); }} />}
      {rows.error && <div className="status status-error" role="alert">{rows.error}</div>}
      <ul className="cl-list">
        {rows.data?.map((r) => <RequestCard key={`${r.id}:${r.state}`} row={r} api={api} team={team} onChanged={rows.reload} onMakeLink={() => onMakeLink(r)} />)}
      </ul>
    </section>
  );
}

export function AskForm({ api, client = "", onClose, onDone }: { api: LinksApi; client?: string; onClose: () => void; onDone: () => void }) {
  const [form, setForm] = useState({ client_name: client, need: "", problem: "", example_url: "", budget: "", deadline: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const text = (key: keyof typeof form) => ({ value: form[key], onChange: (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value }) });

  async function picture(file: File | undefined) {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      const url = await api.picture(file);
      setForm((f) => ({ ...f, example_url: url }));
    } catch (e) {
      setError(message(e));
    }
    setBusy(false);
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const v = Object.fromEntries(Object.entries(form).map(([k, value]) => [k, value.trim() || null]));
      await api.ask({ ...v, client_name: form.client_name.trim(), need: form.need.trim() } as Parameters<LinksApi["ask"]>[0]);
      onDone();
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }
  return (
    <form className="cl-form" onSubmit={submit} aria-label="Ask for a price">
      <div className="cl-fields">
        <label>Client<input {...text("client_name")} required maxLength={150} autoComplete="off" /></label>
        <label>Budget (if you know it)<input {...text("budget")} maxLength={100} /></label>
        <label>Needed by<input {...text("deadline")} maxLength={100} /></label>
      </div>
      <div className="cl-fields cl-wide">
        <label>What do they need?<textarea {...text("need")} required minLength={3} maxLength={4000} rows={3} /></label>
        <label>What problem does it solve?<textarea {...text("problem")} maxLength={4000} rows={2} /></label>
        <label>Example link<input {...text("example_url")} type="url" maxLength={2048} placeholder="https://" /></label>
        <label>Or add a picture<input type="file" accept="image/*" onChange={(e) => void picture(e.target.files?.[0])} /></label>
      </div>
      {error && <div className="status status-error" role="alert">{error}</div>}
      <div className="cl-actions">
        <button type="submit" className="primary" disabled={busy}>{busy ? "Sending…" : "Send"}</button>
        <button type="button" onClick={onClose}>Close</button>
      </div>
    </form>
  );
}

function RequestCard({ row: r, api, team, onChanged, onMakeLink }: { row: CustomRequest; api: LinksApi; team: boolean; onChanged: () => void; onMakeLink: () => void }) {
  const [form, setForm] = useState<"price" | "question" | "decline" | "answer" | null>(null);
  const priced = r.setup_price !== null && (r.state === "quoted" || r.state === "expired");
  const done = () => { setForm(null); onChanged(); };
  return (
    <li className="cl-card" aria-label={`Request for ${r.client_name}`}>
      <div className="cl-card-top">
        <div><strong>{r.client_name}</strong><span className="muted">{team && `${r.asked_by} · `}{day(r.created_at)}</span></div>
        <strong>{STATE[r.state]}</strong>
      </div>
      <p>{r.need}</p>
      {r.problem && <p className="muted">Solves: {r.problem}</p>}
      {(r.budget || r.deadline) && <p className="muted">{[r.budget && `Budget: ${r.budget}`, r.deadline && `Needed by: ${r.deadline}`].filter(Boolean).join(" · ")}</p>}
      {r.example_url && <a href={r.example_url} target="_blank" rel="noreferrer">See the example</a>}
      {r.question && <p><strong>{r.state === "declined" ? "Reason" : "Question"}:</strong> {r.question}</p>}
      {r.answer && <p><strong>Answer:</strong> {r.answer}</p>}
      {priced && (
        <div className="cl-total">
          <ul>
            <li><span>Build</span><strong>{rupees(r.setup_price!)}</strong></li>
            <li><span>Of that, paid upfront</span><span>{rupees(r.upfront_price!)}</span></li>
            {r.monthly_price !== null && <li><span>Each month</span><span>{rupees(r.monthly_price)}</span></li>}
            {r.yearly_price !== null && <li><span>Or each year</span><span>{rupees(r.yearly_price)}</span></li>}
            <li><span>Ready in</span><span>{r.days} days</span></li>
          </ul>
          <p className="cl-lines"><strong>Included:</strong> {r.included}</p>
          <p className="cl-lines"><strong>Not included:</strong> {r.not_included}</p>
          {r.valid_until && <p className="muted">{r.state === "expired" ? "Ran out" : "Valid until"} {day(r.valid_until)}.</p>}
        </div>
      )}
      {form === "price" && <PriceForm row={r} onDone={done} />}
      {form && form !== "price" && <TextForm kind={form} onClose={() => setForm(null)} send={async (text) => {
        if (form === "answer") await api.answer(r.id, text);
        else await replyToRequest(r.id, form === "question" ? { question: text } : { decline: text });
        done();
      }} />}
      {!form && (
        <div className="cl-actions">
          {r.state === "quoted" && <button type="button" className="primary" onClick={onMakeLink}>Make the client link</button>}
          {team && <button type="button" onClick={() => setForm("price")}>{r.setup_price === null ? "Set the price" : "Change the price"}</button>}
          {team && r.state !== "declined" && <button type="button" onClick={() => setForm("question")}>Ask a question</button>}
          {team && r.state !== "declined" && <button type="button" onClick={() => setForm("decline")}>Decline</button>}
          {!team && r.state === "question" && <button type="button" className="primary" onClick={() => setForm("answer")}>Answer</button>}
        </div>
      )}
    </li>
  );
}

const LABEL = { question: "Your question", decline: "Why not?", answer: "Your answer" };

function TextForm({ kind, send, onClose }: { kind: keyof typeof LABEL; send: (text: string) => Promise<void>; onClose: () => void }) {
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <form className="cl-fields cl-wide" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true);
      try { await send(text.trim()); } catch (err) { setError(message(err)); setBusy(false); }
    }}>
      <label>{LABEL[kind]}<textarea value={text} onChange={(e) => setText(e.target.value)} required minLength={3} maxLength={2000} rows={3} /></label>
      {error && <div className="status status-error" role="alert">{error}</div>}
      <div className="cl-actions"><button type="submit" className="primary" disabled={busy}>Send</button><button type="button" onClick={onClose}>Close</button></div>
    </form>
  );
}

const PRICES = [["setup", "Build price (₹)", true], ["upfront", "Paid upfront (₹)", true], ["monthly", "Each month (₹)", false], ["yearly", "Each year (₹)", false]] as const;

function PriceForm({ row, onDone }: { row: CustomRequest; onDone: () => void }) {
  const start = (paise: number | null) => (paise === null ? "" : String(paise / 100));
  const [form, setForm] = useState({
    setup: start(row.setup_price), upfront: start(row.upfront_price), monthly: start(row.monthly_price), yearly: start(row.yearly_price),
    days: String(row.days ?? ""), included: row.included ?? "", not_included: row.not_included ?? "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const text = (key: keyof typeof form) => ({ value: form[key], onChange: (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value }) });
  async function submit(e: FormEvent) {
    e.preventDefault();
    const paise = (v: string) => Math.round(Number(v) * 100);
    if ([form.setup, form.upfront, form.monthly, form.yearly].some((v) => !Number.isFinite(Number(v)) || Number(v) < 0)) return setError("Enter prices in rupees, like 3999.");
    setBusy(true);
    setError(null);
    try {
      await setQuote(row.id, {
        setup_price: paise(form.setup), upfront_price: paise(form.upfront), monthly_price: form.monthly ? paise(form.monthly) : null,
        yearly_price: form.yearly ? paise(form.yearly) : null, days: Number(form.days), included: form.included.trim(), not_included: form.not_included.trim(),
      });
      onDone();
    } catch (err) {
      setError(message(err));
      setBusy(false);
    }
  }
  return (
    <form className="cl-price-form" onSubmit={submit} aria-label={`Price for ${row.client_name}`}>
      <div className="cl-fields">
        {PRICES.map(([key, label, required]) => <label key={key}>{label}<input {...text(key)} inputMode="decimal" required={required} /></label>)}
        <label>Ready in (days)<input {...text("days")} type="number" min={1} max={365} required /></label>
      </div>
      <div className="cl-fields cl-wide">
        <label>What&apos;s included (one per line)<textarea {...text("included")} required minLength={3} rows={4} /></label>
        <label>What&apos;s not included<textarea {...text("not_included")} required minLength={3} rows={2} /></label>
      </div>
      <p className="muted">The rest of the build price is due before the store goes live. The price is valid for 15 days.</p>
      {error && <div className="status status-error" role="alert">{error}</div>}
      <div className="cl-actions"><button type="submit" className="primary" disabled={busy}>Save the price</button></div>
    </form>
  );
}
