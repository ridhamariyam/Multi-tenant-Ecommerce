import { useCallback, useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { askForNewLink, linkPicture, openLink, payLink, saveDetails, sendPasswordAgain } from "../../api/clientLinks";
import type { ClientView, SaveInput } from "../../api/clientLinks";
import { payOrder } from "../billing/razorpayCheckout";
import LaunchingSoon from "../billing/LaunchingSoon";
import AuthShell, { SITE_URL } from "../ecommee-auth/AuthShell";
import { DeliveryStep, Field, LookStep, ProductsStep, Step, UploadContext, useRunner } from "../onboarding/StartWizard";
import "../onboarding/onboarding.css";
import Total, { rupees } from "./Total";
import { useData } from "./useData";
import "./client-links.css";

const STEPS = ["You", "Look", "Products", "Delivery & payments", "Your design", "Check & pay"];
const EVERY_MS = 4000;
const WAIT_MS = 90_000;

/** The private link a new client opens: add their details, check everything, pay. Or what to do when it has run out. */
export default function JoinPage() {
  const { token = "" } = useParams();
  const load = useCallback(() => openLink(token), [token]);
  const page = useData<ClientView>(load);
  const [saved, setSaved] = useState<ClientView | null>(null);
  const [confirming, setConfirming] = useState(false);
  const upload = useCallback((file: File) => linkPicture(token, file), [token]);
  const view = saved ?? page.data;

  let card;
  if (page.error) card = <><h1>This link didn&apos;t open</h1><p>{page.error}</p></>;
  else if (!view) card = <p aria-live="polite">Opening your link…</p>;
  else if (view.state === "paid") card = <Registered view={view} token={token} />;
  else if (view.state !== "active") card = <RunOut view={view} token={token} reload={() => { setSaved(null); page.reload(); }} />;
  else if (confirming) card = <Confirming token={token} onPaid={setSaved} />;
  else card = <Details view={view} token={token} onSaved={setSaved} onPaid={() => setConfirming(true)} />;
  return (
    <UploadContext.Provider value={upload}>
      <AuthShell wide title="Your own online store." lead="Set up with the Ecommee team."
        points={["Add your shop's details: every step saves, so you can stop and carry on", "Check everything before you pay", "We build it, you approve it"]}>
        <div className="onboarding-card cl-join">{card}</div>
      </AuthShell>
    </UploadContext.Provider>
  );
}

function RunOut({ view, token, reload }: { view: ClientView; token: string; reload: () => void }) {
  const [asked, setAsked] = useState(view.asked);
  const { busy, error, run } = useRunner();
  const ask = () => run({}, async () => {
    try {
      await askForNewLink(token);
      setAsked(true);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) reload(); // renewed in the meantime: show the working link
      else throw e;
    }
  });
  return (
    <>
      <h1>This link has {view.state === "expired" ? "expired" : "been cancelled"}</h1>
      {asked ? (
        <p role="status">We&apos;ve told the Ecommee team. They will send you a new link for {view.shop_name} on WhatsApp.</p>
      ) : (
        <>
          <p>Links work for 7 days to keep your details safe. Ask for a new one for {view.shop_name}; nothing you added is lost.</p>
          {error && <div className="status status-error" role="alert">{error}</div>}
          <button type="button" className="primary" disabled={busy} onClick={() => void ask()}>{busy ? "Asking…" : "Ask for a new link"}</button>
        </>
      )}
    </>
  );
}

/** The first step that still needs something. */
export function firstOpenStep(missing: string[]): number {
  const at = [["You", 0], ["Look", 1], ["Products", 2], ["Delivery", 3]].find(([name]) => missing.some((m) => m.startsWith(String(name))));
  return at ? Number(at[1]) : STEPS.length - 1;
}

function Details({ view, token, onSaved, onPaid }: { view: ClientView; token: string; onSaved: (v: ClientView) => void; onPaid: () => void }) {
  const [step, setStep] = useState(() => firstOpenStep(view.missing));
  const save = async (body: SaveInput) => { onSaved(await saveDetails(token, body)); };
  const go = (to: number) => { setStep(to); window.scrollTo?.({ top: 0 }); };
  const next = () => go(step + 1);
  const back = () => go(step - 1);
  const shared = { answers: view.answers, save: (answers: SaveInput["answers"]) => save({ answers }), onDone: next, onBack: back };
  return (
    <>
      <p className="onboarding-step-count">{view.shop_name} · Step {step + 1} of {STEPS.length}: {STEPS[step]}</p>
      <div className="onboarding-progress" aria-hidden="true"><span style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>
      {step === 0 && <YouStep view={view} save={save} onDone={next} />}
      {step === 1 && <LookStep {...shared} />}
      {step === 2 && <ProductsStep {...shared} />}
      {step === 3 && <DeliveryStep {...shared} />}
      {step === 4 && <DesignStep view={view} save={save} onDone={next} onBack={back} />}
      {step === 5 && <Review view={view} token={token} onBack={back} onFix={() => go(firstOpenStep(view.missing))} onPaid={onPaid} />}
    </>
  );
}

function YouStep({ view, save, onDone }: { view: ClientView; save: (body: SaveInput) => Promise<void>; onDone: () => void }) {
  const [form, setForm] = useState({ name: view.client_name ?? "", email: view.email ?? "", town: view.answers.shop?.town ?? "", instagram: view.answers.shop?.instagram ?? "" });
  const { busy, error, errors, run } = useRunner();
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value });
  return (
    <Step title={`Hello ${view.client_name}`} lead={`This is your private link to set up ${view.shop_name}. Please don't share it.`} busy={busy} error={error} onSubmit={(e) => {
      e.preventDefault();
      const local: Record<string, string> = {};
      if (!form.name.trim()) local.name = "Enter your name.";
      if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) local.email = "Enter a valid email.";
      if (form.instagram.trim() && !/^https:\/\//.test(form.instagram.trim())) local.instagram = "Paste the full link, starting with https://";
      void run(local, async () => {
        await save({ client_name: form.name.trim(), email: form.email.trim(), answers: { shop: { town: form.town.trim(), instagram: form.instagram.trim() } } });
        onDone();
      });
    }}>
      <Field label="Your name" error={errors.name}><input value={form.name} onChange={set("name")} autoComplete="name" /></Field>
      <Field label="Email" error={errors.email} hint="You'll sign in with this. After you pay, we send a link here to choose your password."><input type="email" value={form.email} onChange={set("email")} autoComplete="email" /></Field>
      <Field label="Town / district (optional)"><input value={form.town} onChange={set("town")} /></Field>
      <Field label="Instagram page link (optional)" error={errors.instagram}><input value={form.instagram} onChange={set("instagram")} placeholder="https://www.instagram.com/yourshop" /></Field>
    </Step>
  );
}

/** The template level and own domain. The total is the server's, updated as they choose. */
function DesignStep({ view, save, onDone, onBack }: { view: ClientView; save: (body: SaveInput) => Promise<void>; onDone: () => void; onBack: () => void }) {
  const { busy, error, run } = useRunner();
  const quote = view.quote;
  if (!quote) return null;
  const choose = (body: SaveInput) => void run({}, () => save(body));
  return (
    <Step title="Your design" lead={view.levels.length ? "Choose how your store is designed. You pay for it once. We agree the exact design with you before we build." : "Your design is part of your quote."}
      busy={busy} error={error} onBack={onBack} onSubmit={(e) => { e.preventDefault(); onDone(); }}>
      {view.levels.length > 0 && (
        <fieldset className="cl-templates">
          <legend>Template</legend>
          {view.levels.map((l) => (
            <label key={l.key} className="cl-template cl-level">
              <input type="radio" name="level" checked={quote.level === l.key} disabled={busy} onChange={() => choose({ level: l.key })} />
              <span><strong>{l.name} · {l.amount ? rupees(l.amount) : "Free"}</strong><span className="muted">{l.description}</span></span>
            </label>
          ))}
        </fieldset>
      )}
      <label className="cl-check cl-domain">
        <input type="checkbox" checked={quote.own_domain} disabled={busy} onChange={(e) => choose({ own_domain: e.target.checked })} />
        <span><strong>Connect my own domain (like yourshop.com)</strong><span className="muted">{view.domain_note} Without it, your store is at yourshop.ecommee.online.</span></span>
      </label>
      <Total quote={quote} />
    </Step>
  );
}

const POLICIES = [["terms", "Terms of service"], ["privacy", "Privacy policy"], ["refund", "Refund policy"]] as const;
const PAGES: Record<string, string> = { terms: "/terms", privacy: "/privacy", refund: "/refund-policy" };

function Review({ view, token, onBack, onFix, onPaid }: { view: ClientView; token: string; onBack: () => void; onFix: () => void; onPaid: () => void }) {
  const [agreed, setAgreed] = useState(false);
  const { busy, error, errors, run } = useRunner();
  const quote = view.quote;
  if (!quote) return null;
  if (view.missing.length > 0) {
    return (
      <div className="status status-error" role="alert">
        <p>A few things are missing:</p>
        <ul>{view.missing.map((m) => <li key={m}>{m}</li>)}</ul>
        <button type="button" className="primary" onClick={onFix}>Add them</button>
      </div>
    );
  }
  const pay = async () => {
    let order;
    try {
      order = await payLink(token, view.policies);
    } catch (e) {
      if (e instanceof ApiError && e.code === "ALREADY_PAID") return onPaid();
      throw e;
    }
    let failed: string | null = null;
    const result = await payOrder({ keyId: order.key_id, orderId: order.order_id, amount: order.amount, description: order.label, email: view.email }, (m) => { failed = m; });
    if (result.kind === "dismissed") throw new Error(failed ?? "Payment window closed. If you did pay, we'll see it here in a minute; otherwise nothing was charged.");
    onPaid();
  };
  const period = quote.billing_period === "yearly" ? "year" : "month";
  return (
    <Step title="Check and pay" lead="Please read this before you pay." busy={busy} error={error} onBack={onBack} submit={`Pay ${rupees(quote.total)}`} onSubmit={(e) => {
      e.preventDefault();
      void run(agreed ? {} : { agreed: "Please tick this first." }, pay);
    }}>
      <section className="cl-review">
        <h2>{quote.plan_name}, paid {quote.billing_period}</h2>
        <ul className="cl-included">{view.included.map((line) => <li key={line}>{line}</li>)}</ul>
        {quote.plan_code === "PRO" && <LaunchingSoon />}
        {view.not_included && <p><strong>Not included:</strong> {view.not_included}</p>}
        {view.build_days && <p>Your store is ready in <strong>{view.build_days} days</strong> from today&apos;s payment. If your answer to the preview takes longer than a day, the date moves by the same number of days.</p>}
      </section>
      <Total quote={quote} />
      {quote.own_domain && <p>{view.domain_note}</p>}
      <section className="cl-review">
        <h2>Refunds</h2>
        <ul>{view.refund_terms.map((line) => <li key={line}>{line}</li>)}</ul>
      </section>
      <label className="cl-check cl-agree">
        <input type="checkbox" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
        <span>I have read and accept the {POLICIES.map(([key, name], i) => (
          <span key={key}>{i === 0 ? "" : i === POLICIES.length - 1 ? " and the " : ", "}<a href={`${SITE_URL}${PAGES[key]}`} target="_blank" rel="noreferrer">{name}</a></span>
        ))}. From the next {period} I pay {rupees(quote.then)} a {period}.</span>
      </label>
      {errors.agreed && <p className="field-error" role="alert">{errors.agreed}</p>}
    </Step>
  );
}

/** Razorpay's window said "paid". We wait for Razorpay to tell our server: only that registers the store. */
function Confirming({ token, onPaid }: { token: string; onPaid: (v: ClientView) => void }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const started = Date.now();
    const timer = window.setInterval(async () => {
      const view = await openLink(token).catch(() => null);
      if (view?.state === "paid") onPaid(view);
      else if (Date.now() - started > WAIT_MS) setSlow(true);
    }, EVERY_MS);
    return () => window.clearInterval(timer);
  }, [token, onPaid]);
  return (
    <div role="status">
      <h1>Confirming your payment…</h1>
      {slow
        ? <p>This is taking longer than usual. Your payment is safe: please don&apos;t pay again. You can close this page, and we&apos;ll email you as soon as it is confirmed.</p>
        : <p>This usually takes a few seconds. Please don&apos;t pay again.</p>}
    </div>
  );
}

function Registered({ view, token }: { view: ClientView; token: string }) {
  const [sent, setSent] = useState(false);
  const { busy, error, run } = useRunner();
  return (
    <>
      <div className="onboarding-tick" aria-hidden="true">✓</div>
      <h1>{view.shop_name} is registered</h1>
      <p>Thank you, your payment is received and we have started on your store.</p>
      <p>We sent an email to <strong>{view.sign_in_email}</strong> with a link to choose your password. Then sign in to follow the work, see your preview and ask for changes.</p>
      {error && <div className="status status-error" role="alert">{error}</div>}
      <div className="cl-actions">
        <a className="btn primary" href="../signin">Go to sign in</a>
        {sent
          ? <span role="status">Sent. Please check your spam folder too.</span>
          : <button type="button" disabled={busy} onClick={() => void run({}, async () => { await sendPasswordAgain(token); setSent(true); })}>{busy ? "Sending…" : "Send the email again"}</button>}
      </div>
    </>
  );
}
