import LaunchingSoon from "../billing/LaunchingSoon";
import { createContext, useContext, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { confirmSetupFee, getBilling, startSetupFeeCheckout } from "../../api/billing";
import type { Plan } from "../../api/billing";
import { ApiError } from "../../api/client";
import { getApplication, isApplication, saveApplication, submitApplication, uploadPicture } from "../../api/onboarding";
import type { Answers, Application, SignupProduct } from "../../api/onboarding";
import { listMyBrands, registerBrand } from "../../api/platform";
import { useAuth } from "../../auth/AuthContext";
import { payOrder } from "../billing/razorpayCheckout";
import { useFlag } from "../../flags/FlagsContext";
import { forgetReferral, partnerCode, referralCode, rememberPartnerCode, rememberReferral } from "../referrals/referralCode";
import InReview from "./InReview";
import SignupClosed from "./SignupClosed";
import "./onboarding.css";
import AuthShell from "../ecommee-auth/AuthShell";

export const STEPS = ["You", "Your shop", "Look", "Products", "Delivery & payments", "Plan & pay"] as const;
const MIN_PASSWORD = 10;
const MIN_PRODUCTS = 3;
const MAX_PRODUCTS = 15;
const SUBDOMAIN = /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/;
const AREAS = ["All of India", "All of Kerala", "My district only"];
const RETURNS = ["No returns or exchanges", "Exchange only, within 7 days", "Returns and exchanges, within 7 days"];
const REDIRECT_SECONDS = 4;
const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;

/** The first step that still needs something (where a returning client carries on). */
export function firstStep(app: Application | null): number {
  if (!app) return 1;
  const order: [string, number][] = [["Look", 2], ["Products", 3], ["Delivery", 4], ["Plan", 5]];
  for (const [prefix, step] of order) if (app.missing.some((m) => m.startsWith(prefix))) return step;
  if (!app.answers.shop) return 1;
  return app.status === "CHANGES_REQUESTED" ? 2 : 5;
}

type Errors = Record<string, string>;

/** Where the steps upload pictures: the signed-in brand, or a client's private link. */
export const UploadContext = createContext<(file: File) => Promise<string>>(async (file) => (await uploadPicture(file)).data.url);
/** Saves one step; the caller keeps the answer. */
type SaveStep = (part: Partial<Answers>) => Promise<unknown>;

/** "Start your store": six steps; each saves, so a client can stop and carry on later. */
export default function StartWizard() {
  const { merchant, user, checking, openBrand } = useAuth();
  const [params] = useSearchParams();
  const [app, setApp] = useState<Application | null>(null);
  const [answers, setAnswers] = useState<Answers>({});
  const [step, setStep] = useState<number | null>(null);
  const [done, setDone] = useState<Application | null>(null);
  const [live, setLive] = useState(false);
  const [registered, setRegistered] = useState<{ name: string; subdomain: string } | null>(null);
  const tenant = user?.tenant_id ?? null;
  const signupOpen = useFlag("public_signup");
  const navigate = useNavigate();

  useEffect(() => { rememberReferral(params.toString()); rememberPartnerCode(params.toString()); rememberPlan(params.toString()); }, [params]);

  // Where to start: no account → step 1; account but no brand open → open theirs, or step 2; brand → its sign-up.
  useEffect(() => {
    if (checking) return;
    let on = true;
    (async () => {
      if (!merchant && !tenant) { if (on) setStep(0); return; }
      if (!tenant) {
        const brands = await listMyBrands().then((r) => r.data).catch(() => []);
        const mine = brands.find((b) => b.role === "OWNER") ?? brands[0];
        if (mine) await openBrand(mine.brand.id);
        else if (on) setStep(1);
        return;
      }
      const loaded = await getApplication().then((r) => (isApplication(r.data) ? r.data : null)).catch(() => null);
      if (!on) return;
      if (loaded?.status === "LIVE") { setLive(true); return; }
      if (loaded?.status === "SUBMITTED") { setDone(loaded); return; }
      setApp(loaded);
      setAnswers(loaded?.answers ?? {});
      setStep(firstStep(loaded));
    })();
    return () => { on = false; };
  }, [checking, merchant, tenant, openBrand]);

  if (registered) return <Registered {...registered} onContinue={() => navigate("/", { replace: true })} />;
  if (live) return <Navigate to="/" replace />;
  if (done) return <InReview application={done} />;
  if (step === null) return <div className="state" role="status">Loading…</div>;
  // Closed to new people; whoever already has an account carries on.
  if (step === 0 && !signupOpen) return <SignupClosed />;

  const save = async (part: Partial<Answers>, extra: { plan_code?: string; billing_period?: string } = {}) => {
    const saved = await saveApplication({ answers: part, ...extra });
    setApp(saved.data);
    setAnswers(saved.data.answers);
    return saved.data;
  };
  const next = () => setStep((s) => Math.min((s ?? 0) + 1, STEPS.length - 1));
  const back = step > 2 || (step === 2 && !tenant) ? () => setStep(step - 1) : undefined;

  return (
    <AuthShell
      wide
      title="Start your store."
      lead="Tell us about your shop in six short steps. Pay the setup fee and your first month, we build your store in 7 days, and your month starts the day it goes live."
      points={["Have ready: your logo and photos of 3 products", "Every step saves: stop and carry on any time", "Help on WhatsApp in Malayalam or English"]}
      aside={<>Already a client? <a href="signin">Log in</a></>}
    >
      <div className="onboarding-card">
        <p className="onboarding-step-count">Step {step + 1} of {STEPS.length}</p>
        <div className="onboarding-progress" aria-hidden="true"><span style={{ width: `${((step + 1) / STEPS.length) * 100}%` }} /></div>
        {app?.status === "CHANGES_REQUESTED" && app.review_note && (
          <div className="onboarding-note" role="note"><strong>From our team:</strong> <span>{app.review_note}</span></div>
        )}
        {step >= 2 && tenant && app?.status !== "CHANGES_REQUESTED" && (
          <p className="onboarding-skip muted">
            Your store is ready to look around. <button type="button" className="link" onClick={() => navigate("/", { replace: true })}>Skip for now</button> and finish these details later from Start your store.
          </p>
        )}
        {step === 0 && <AccountStep onDone={next} />}
        {step === 1 && <ShopStep planSaved={!!app?.plan_code} hasBrand={!!tenant} answers={answers} openBrand={openBrand} save={save} onDone={next} onRegistered={setRegistered} />}
        {step === 2 && <LookStep answers={answers} save={save} onDone={next} onBack={back} />}
        {step === 3 && <ProductsStep answers={answers} save={save} onDone={next} onBack={back} />}
        {step === 4 && <DeliveryStep answers={answers} save={save} onDone={next} onBack={back} />}
        {step === 5 && <PlanStep app={app} save={save} onBack={back} onSubmitted={setDone} />}
      </div>
    </AuthShell>
  );
}

export function Step({ title, lead, onSubmit, onBack, busy, error, children, submit = "Next" }: {
  title: string; lead?: string; onSubmit: (e: FormEvent) => void; onBack?: () => void; busy: boolean; error: string | null; children: ReactNode; submit?: string;
}) {
  return (
    <form className="form onboarding-form" onSubmit={onSubmit} noValidate>
      <h1>{title}</h1>
      {lead && <p className="muted">{lead}</p>}
      {children}
      {error && <div className="status status-error" role="alert">{error}</div>}
      <div className="onboarding-actions">
        {onBack && <button type="button" className="secondary" onClick={onBack} disabled={busy}>Back</button>}
        <button type="submit" className="primary" disabled={busy}>{busy ? "Saving…" : submit}</button>
      </div>
    </form>
  );
}

export function Field({ label, error, hint, children }: { label: string; error?: string; hint?: string; children: ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && !error && <span className="field-hint muted">{hint}</span>}
      {error && <span className="field-error" role="alert">{error}</span>}
    </label>
  );
}

export function useRunner() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  async function run(local: Errors, work: () => Promise<void>) {
    setErrors(local);
    setError(null);
    if (Object.keys(local).length) return;
    setBusy(true);
    try {
      await work();
    } catch (e) {
      if (e instanceof ApiError && e.details.length) {
        setErrors(Object.fromEntries(e.details.filter((d) => d.field).map((d) => [String(d.field).split(".").pop(), (d.message ?? "").replace(/^Value error,\s*/i, "")])));
      }
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }
  return { busy, error, errors, run };
}

function AccountStep({ onDone }: { onDone: () => void }) {
  const { merchantRegister } = useAuth();
  const [form, setForm] = useState({ name: "", phone: "", email: "", password: "" });
  const { busy, error, errors, run } = useRunner();
  const input = (key: keyof typeof form, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <input value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} aria-invalid={!!errors[key]} {...props} />
  );
  return (
    <Step title="You" lead="Register free. Pay when you're ready. You'll use this account to log in to your store." busy={busy} error={error} onSubmit={(e) => {
      e.preventDefault();
      const local: Errors = {};
      if (!form.name.trim()) local.name = "Enter your name.";
      if (!/^\+?[0-9][0-9 -]{8,}$/.test(form.phone.trim())) local.phone = "Enter your WhatsApp number.";
      if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) local.email = "Enter a valid email.";
      if (form.password.length < MIN_PASSWORD) local.password = `Use at least ${MIN_PASSWORD} characters.`;
      void run(local, async () => {
        await merchantRegister({ name: form.name.trim(), email: form.email.trim(), password: form.password, phone: form.phone.trim() });
        onDone();
      });
    }}>
      <Field label="Your name" error={errors.name}>{input("name", { autoComplete: "name" })}</Field>
      <Field label="WhatsApp number" error={errors.phone} hint="We'll message you here when your store is live.">{input("phone", { type: "tel", autoComplete: "tel" })}</Field>
      <Field label="Email" error={errors.email}>{input("email", { type: "email", autoComplete: "email" })}</Field>
      <Field label="Password" error={errors.password}>{input("password", { type: "password", autoComplete: "new-password" })}</Field>
      <p className="muted">Already have an account? <a href="signin">Log in</a> and we'll carry on where you stopped.</p>
      {/* The team registers a client from the super admin console: only the owner and the store's name and address, no steps. */}
      <p className="muted onboarding-team">Ecommee team? <a href="/superadmin">Register a client in the super admin console</a>: no details or photos needed.</p>
    </Step>
  );
}

function ShopStep({ hasBrand, planSaved, answers, openBrand, save, onDone, onRegistered }: {
  hasBrand: boolean; planSaved: boolean; answers: Answers; openBrand: (id: string, token?: string) => Promise<void>;
  save: (part: Partial<Answers>, extra?: { plan_code?: string }) => Promise<Application>; onDone: () => void;
  onRegistered: (store: { name: string; subdomain: string }) => void;
}) {
  const [form, setForm] = useState({ name: "", subdomain: "", town: answers.shop?.town ?? "", instagram: answers.shop?.instagram ?? "" });
  const { busy, error, errors, run } = useRunner();
  const partnerOn = useFlag("partners");
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value });
  return (
    <Step title="Your shop" lead="The name shoppers will see, and where your shop is." busy={busy} error={error} onSubmit={(e) => {
      e.preventDefault();
      const local: Errors = {};
      const subdomain = form.subdomain.trim().toLowerCase();
      if (!hasBrand && !form.name.trim()) local.name = "Enter your store's name.";
      if (!hasBrand && subdomain && !SUBDOMAIN.test(subdomain)) local.subdomain = "Use lowercase letters, numbers and hyphens.";
      if (form.instagram.trim() && !/^https:\/\//.test(form.instagram.trim())) local.instagram = "Paste the full link, starting with https://";
      void run(local, async () => {
        let created: Awaited<ReturnType<typeof registerBrand>> | null = null;
        if (!hasBrand) {
          const ref = referralCode();
          const partner = partnerCode();
          created = await registerBrand({
            name: form.name.trim(), ...(subdomain.length >= 2 ? { subdomain } : {}),
            ...(ref ? { referral_code: ref } : {}), ...(partner ? { partner_code: partner } : {}),
          });
          forgetReferral();
          await openBrand(created.data.brand.id, created.data.token.access_token);
        }
        const shop = { shop: { town: form.town.trim(), instagram: form.instagram.trim() } };
        // The plan picked on the website is saved with the store, so it is still there if they skip the rest.
        const picked = planSaved ? "" : rememberedPlan();
        if (picked) await save(shop, { plan_code: picked }).catch(() => save(shop)); // that plan came off sale: carry on without it
        else await save(shop);
        // A new brand: say so, then the dashboard. The other steps wait in Start your store.
        if (created) onRegistered({ name: created.data.store.name || form.name.trim(), subdomain: created.data.store.subdomain });
        else onDone();
      });
    }}>
      {!hasBrand && partnerOn && partnerCode() && (
        <p className="notice">Partner code <strong>{partnerCode()}</strong> will be linked to your store.</p>
      )}
      {!hasBrand && (
        <>
          <Field label="Store name" error={errors.name}><input value={form.name} onChange={set("name")} aria-invalid={!!errors.name} /></Field>
          <Field label="Web address (optional)" error={errors.subdomain} hint="yourshop.ecommee.online — we'll make one from the name if you leave this empty.">
            <input value={form.subdomain} onChange={set("subdomain")} aria-invalid={!!errors.subdomain} placeholder="yourshop" />
          </Field>
        </>
      )}
      <Field label="Town / district (optional)" error={errors.town}><input value={form.town} onChange={set("town")} aria-invalid={!!errors.town} /></Field>
      <Field label="Instagram page link (optional)" error={errors.instagram}><input value={form.instagram} onChange={set("instagram")} placeholder="https://www.instagram.com/yourshop" /></Field>
    </Step>
  );
}

function PictureInput({ label, value, error, onChange }: { label: string; value: string; error?: string; onChange: (url: string) => void }) {
  const upload = useContext(UploadContext);
  const [state, setState] = useState<{ busy: boolean; error: string | null }>({ busy: false, error: null });
  return (
    <div className="field onboarding-picture">
      <span className="field-label">{label}</span>
      <div className="onboarding-picture-row">
        {value ? <img src={value} alt="" /> : <span className="onboarding-picture-empty" aria-hidden="true">No picture yet</span>}
        <label className="btn secondary">
          {state.busy ? "Uploading…" : value ? "Change" : "Upload"}
          <input type="file" accept="image/jpeg,image/png,image/webp" aria-label={label} className="visually-hidden" disabled={state.busy} onChange={async (e) => {
            const file = e.target.files?.[0];
            if (!file) return;
            setState({ busy: true, error: null });
            try {
              onChange(await upload(file));
              setState({ busy: false, error: null });
            } catch (err) {
              setState({ busy: false, error: err instanceof Error ? err.message : String(err) });
            }
          }} />
        </label>
      </div>
      {(state.error || error) && <span className="field-error" role="alert">{state.error ?? error}</span>}
    </div>
  );
}

export function LookStep({ answers, save, onDone, onBack }: { answers: Answers; save: SaveStep; onDone: () => void; onBack?: () => void }) {
  const [form, setForm] = useState({ logo_url: "", color: "#5F259F", tagline: "", about: "", ...answers.look });
  const { busy, error, errors, run } = useRunner();
  return (
    <Step title="Look" lead="Your logo and colour, and a few words about your shop." busy={busy} error={error} onBack={onBack} onSubmit={(e) => {
      e.preventDefault();
      const local: Errors = {};
      if (!form.logo_url) local.logo_url = "Upload your logo.";
      if (!form.about.trim()) local.about = "Tell shoppers about your shop.";
      void run(local, async () => { await save({ look: { ...form, tagline: form.tagline.trim(), about: form.about.trim() } }); onDone(); });
    }}>
      <PictureInput label="Logo" value={form.logo_url} error={errors.logo_url} onChange={(url) => setForm({ ...form, logo_url: url })} />
      <Field label="Brand colour"><input type="color" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })} /></Field>
      <Field label="Short tagline (optional)"><input value={form.tagline} maxLength={120} onChange={(e) => setForm({ ...form, tagline: e.target.value })} /></Field>
      <Field label="About your shop" error={errors.about}><textarea rows={4} value={form.about} aria-invalid={!!errors.about} onChange={(e) => setForm({ ...form, about: e.target.value })} /></Field>
    </Step>
  );
}

const emptyProduct = (category = ""): SignupProduct => ({ name: "", price: "", photo_url: "", category });
const complete = (p: SignupProduct) => !!p.photo_url && !!p.name.trim() && Number(p.price) > 0;

export function ProductsStep({ answers, save, onDone, onBack }: { answers: Answers; save: SaveStep; onDone: () => void; onBack?: () => void }) {
  const [categories, setCategories] = useState((answers.catalogue?.categories ?? []).join("\n"));
  const names = categories.split("\n").map((c) => c.trim()).filter(Boolean);
  const saved = answers.catalogue?.products ?? [];
  const [products, setProducts] = useState<SignupProduct[]>(saved.length ? saved : [emptyProduct(), emptyProduct(), emptyProduct()]);
  const { busy, error, errors, run } = useRunner();
  const update = (i: number, change: Partial<SignupProduct>) => setProducts(products.map((p, n) => (n === i ? { ...p, ...change } : p)));
  return (
    <Step title="Products" lead={`Your categories, and ${MIN_PRODUCTS} to 5 products with photos (up to 15 on Pro). We add them for you; you can add the rest later.`}
      busy={busy} error={error} onBack={onBack} onSubmit={(e) => {
        e.preventDefault();
        const local: Errors = {};
        const filled = products.filter((p) => p.name.trim() || p.photo_url || String(p.price).trim());
        if (!names.length) local.categories = "Add at least one category.";
        if (filled.length < MIN_PRODUCTS || !filled.every(complete)) local.products = `Add at least ${MIN_PRODUCTS} products, each with a photo, name and price.`;
        void run(local, async () => {
          await save({ catalogue: { categories: names, products: filled.map((p) => ({ ...p, name: p.name.trim(), price: Number(p.price), category: p.category || names[0] })) } });
          onDone();
        });
      }}>
      <Field label="Categories you sell (one per line)" error={errors.categories}>
        <textarea rows={4} value={categories} aria-invalid={!!errors.categories} onChange={(e) => setCategories(e.target.value)} placeholder={"Shirts\nJeans\nKids wear"} />
      </Field>
      <ol className="onboarding-products">
        {products.map((p, i) => (
          <li key={i}>
            <PictureInput label={`Product ${i + 1} photo`} value={p.photo_url} onChange={(url) => update(i, { photo_url: url })} />
            <div className="onboarding-product-fields">
              <Field label="Name"><input value={p.name} onChange={(e) => update(i, { name: e.target.value })} /></Field>
              <Field label="Price (₹)"><input inputMode="decimal" value={String(p.price)} onChange={(e) => update(i, { price: e.target.value })} /></Field>
              <Field label="Category">
                <select value={p.category} onChange={(e) => update(i, { category: e.target.value })}>
                  <option value="">Choose…</option>
                  {names.map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
              </Field>
            </div>
            {products.length > MIN_PRODUCTS && <button type="button" className="link" onClick={() => setProducts(products.filter((_, n) => n !== i))}>Remove</button>}
          </li>
        ))}
      </ol>
      {errors.products && <p className="field-error" role="alert">{errors.products}</p>}
      {products.length < MAX_PRODUCTS && <button type="button" className="secondary" onClick={() => setProducts([...products, emptyProduct(names[0])])}>Add a product</button>}
    </Step>
  );
}

export function DeliveryStep({ answers, save, onDone, onBack }: { answers: Answers; save: SaveStep; onDone: () => void; onBack?: () => void }) {
  const d = answers.delivery ?? {};
  const [form, setForm] = useState({
    area: d.area ?? AREAS[0], charge: d.charge === undefined ? "" : String(d.charge), days: d.days ?? "", cod: d.cod as boolean | undefined,
    returns: d.returns ?? "", address: d.address ?? "", support_whatsapp: d.support_whatsapp ?? "", razorpay_ready: d.razorpay_ready ?? false,
  });
  const { busy, error, errors, run } = useRunner();
  const yesNo = (name: string, value: boolean | undefined, onChange: (v: boolean) => void) => (
    <span className="onboarding-choices">
      <label><input type="radio" name={name} checked={value === true} onChange={() => onChange(true)} /> Yes</label>
      <label><input type="radio" name={name} checked={value === false} onChange={() => onChange(false)} /> No</label>
    </span>
  );
  return (
    <Step title="Delivery & payments" lead="How you deliver, and how shoppers pay." busy={busy} error={error} onBack={onBack} onSubmit={(e) => {
      e.preventDefault();
      const local: Errors = {};
      if (!(Number(form.charge) >= 0) || form.charge.trim() === "") local.charge = "Enter your delivery charge (0 for free delivery).";
      if (!form.days.trim()) local.days = "Enter your usual delivery time.";
      if (form.cod === undefined) local.cod = "Choose whether you take cash on delivery.";
      if (!form.returns) local.returns = "Choose your returns policy.";
      if (!form.address.trim()) local.address = "Enter your shop address.";
      void run(local, async () => {
        await save({ delivery: { ...form, charge: Number(form.charge), days: form.days.trim(), address: form.address.trim(), support_whatsapp: form.support_whatsapp.trim() } });
        onDone();
      });
    }}>
      <Field label="Where do you deliver?">
        <select value={form.area} onChange={(e) => setForm({ ...form, area: e.target.value })}>{AREAS.map((a) => <option key={a}>{a}</option>)}</select>
      </Field>
      <Field label="Delivery charge per order (₹)" error={errors.charge}><input inputMode="decimal" value={form.charge} onChange={(e) => setForm({ ...form, charge: e.target.value })} /></Field>
      <Field label="Usual delivery time" error={errors.days}><input value={form.days} placeholder="3–5 days" onChange={(e) => setForm({ ...form, days: e.target.value })} /></Field>
      <Field label="Cash on delivery?" error={errors.cod}>{yesNo("cod", form.cod, (v) => setForm({ ...form, cod: v }))}</Field>
      <Field label="Returns / exchanges" error={errors.returns}>
        <select value={form.returns} onChange={(e) => setForm({ ...form, returns: e.target.value })}>
          <option value="">Choose…</option>
          {RETURNS.map((r) => <option key={r}>{r}</option>)}
        </select>
      </Field>
      <Field label="Shop address (shown on your website)" error={errors.address}><textarea rows={3} value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></Field>
      <Field label="Customer support WhatsApp (optional)"><input type="tel" value={form.support_whatsapp} onChange={(e) => setForm({ ...form, support_whatsapp: e.target.value })} /></Field>
      <Field label="Do you have a Razorpay account for online payments?" hint="No problem if not — we'll help you connect one.">
        {yesNo("razorpay", form.razorpay_ready, (v) => setForm({ ...form, razorpay_ready: v }))}
      </Field>
    </Step>
  );
}

const PLAN_KEY = "ecommee.signupPlan";

/** The website's "Start with Basic" button opens sign-up with ?plan=basic: keep it through account creation. */
function rememberPlan(search: string): void {
  const code = new URLSearchParams(search).get("plan")?.trim().toUpperCase();
  if (code !== "BASIC" && code !== "PRO") return;
  try { sessionStorage.setItem(PLAN_KEY, code); } catch { /* storage off: nothing preselected */ }
}

function rememberedPlan(): string {
  try { return sessionStorage.getItem(PLAN_KEY) ?? ""; } catch { return ""; }
}

function PlanStep({ app, save, onBack, onSubmitted }: {
  app: Application | null; save: (part: Partial<Answers>, extra?: { plan_code?: string; billing_period?: string }) => Promise<Application>;
  onBack?: () => void; onSubmitted: (a: Application) => void;
}) {
  const { merchant } = useAuth();
  const [plans, setPlans] = useState<Plan[] | null>(null);
  const [online, setOnline] = useState(false);
  const [setupPaid, setSetupPaid] = useState(false);
  const [plan, setPlan] = useState<string>(app?.plan_code ?? rememberedPlan());
  const [period, setPeriod] = useState<"monthly" | "yearly">(app?.billing_period ?? "monthly");
  const [missing, setMissing] = useState<string[]>([]);
  const { busy, error, errors, run } = useRunner();
  const submit = async () => onSubmitted((await submitApplication()).data);
  useEffect(() => {
    getBilling().then((r) => {
      setPlans(r.data.plans.filter((p) => p.is_public && (p.code === "BASIC" || p.code === "PRO")));
      setOnline(r.data.online_billing);
      setSetupPaid(!!r.data.subscription?.setup_fee_paid);
    }).catch(() => setPlans([]));
  }, []);
  const chosen = plans?.find((p) => p.code === plan);
  const yearly = period === "yearly";
  const saves = chosen ? chosen.monthly_price * 12 - chosen.yearly_price : 0;
  const priceOf = (p: Plan) => (yearly ? `${rupees(p.yearly_price)}/year` : `${rupees(p.monthly_price)}/month`);
  // Sign-up takes the one-time setup fee and the first month (or year) in one payment; the month starts
  // when the store goes live. Nothing is charged again once paid (or recorded by the team).
  const due = chosen && !setupPaid && !app?.paid;
  const setup = due ? chosen.setup_fee : 0;
  const first = due ? (yearly ? chosen.yearly_price : chosen.monthly_price) : 0;
  const total = setup + first;

  const paying = useRef(false);
  /** Takes the sign-up payment in Razorpay; true once it is confirmed. One at a time, however often Pay is pressed. */
  async function paySetupFee(code: string): Promise<boolean> {
    if (paying.current) return false;
    paying.current = true;
    try {
      return await takePayment(code);
    } catch (e) {
      // Paid already (another tab, or recorded by the team): nothing more to pay.
      if (e instanceof ApiError && e.code === "ALREADY_PAID") {
        setSetupPaid(true);
        return true;
      }
      throw e;
    } finally {
      paying.current = false;
    }
  }

  async function takePayment(code: string): Promise<boolean> {
    const c = (await startSetupFeeCheckout(code, period)).data;
    let failed: string | null = null;
    const result = await payOrder(
      { keyId: c.key_id, orderId: c.order_id, amount: c.amount, description: c.label, email: merchant?.email },
      (message) => { failed = message; },
    );
    if (result.kind === "dismissed") throw new Error(failed ?? "Payment window closed. Nothing was charged.");
    const { kind: _kind, ...signed } = result;
    void _kind;
    await confirmSetupFee(signed);
    setSetupPaid(true);
    return true;
  }

  const submitLabel = !chosen ? "Choose a plan" : online && total > 0 ? `Pay ${rupees(total)}` : "Send for review";
  return (
    <Step title="Plan & pay" lead="Choose your plan. Today you pay the one-time setup fee and your first month together. We build your store, and your month starts the day it goes live." busy={busy} error={error}
      onBack={onBack} submit={submitLabel} onSubmit={(e) => {
        e.preventDefault();
        void run(plan ? {} : { plan: "Choose Basic or Pro first." }, async () => {
          const saved = await save({}, { plan_code: plan, billing_period: period });
          setMissing(saved.missing);
          if (saved.missing.length) return;
          if (online && total > 0 && !(await paySetupFee(plan))) return;
          await submit();
        });
      }}>
      {!plans ? <p className="state" role="status">Loading plans…</p> : (
        <fieldset className="onboarding-plans">
          <legend className="field-label">Plan</legend>
          {plans.map((p) => (
            <label key={p.code} className={plan === p.code ? "onboarding-plan selected" : "onboarding-plan"}>
              <input type="radio" name="plan" checked={plan === p.code} onChange={() => setPlan(p.code)} aria-label={`${p.name} ${priceOf(p)}`} />
              <strong>{p.name}</strong>
              <span>{priceOf(p)}{setupPaid ? " · setup paid" : ` · ${rupees(p.setup_fee)} one-time setup`}</span>
              <span className="muted">Up to {p.code === "PRO" ? 15 : 5} products added for you</span>
            </label>
          ))}
        </fieldset>
      )}
      {errors.plan && <p className="field-error" role="alert">{errors.plan}</p>}
      {plan === "PRO" && <LaunchingSoon />}
      <fieldset className="onboarding-choices">
        <legend className="field-label">Billing</legend>
        <label><input type="radio" name="period" checked={period === "monthly"} onChange={() => setPeriod("monthly")} /> Monthly</label>
        <label><input type="radio" name="period" checked={yearly} onChange={() => setPeriod("yearly")} /> {saves > 0 ? `Yearly (save ${rupees(saves)} a year)` : "Yearly"}</label>
      </fieldset>
      {chosen && (
        <div className="onboarding-total">
          <span>Pay today</span>
          <strong>{rupees(total)}</strong>
          <span className="muted">
            {total > 0
              ? `${rupees(setup)} one-time setup + ${rupees(first)} first ${yearly ? "year" : "month"}, which starts the day your store goes live. Then ${priceOf(chosen)}.`
              : "Setup fee and first month already paid."}
          </span>
        </div>
      )}
      {chosen && total > 0 && (
        <p className="muted">
          Only the first month (or year) can be refunded, until the day after your store goes live. The setup fee is not refundable. Before you pay, read our{" "}
          <a href="https://ecommee.online/refund-policy" target="_blank" rel="noreferrer">refund and cancellation policy</a>.
        </p>
      )}
      {!online && total > 0 && <p className="muted">After you send your details we&apos;ll message you on WhatsApp with a payment link for the setup fee and first month.</p>}
      {missing.length > 0 && (
        <div className="status status-error" role="alert">
          <p>A few things are missing:</p>
          <ul>{missing.map((m) => <li key={m}>{m}</li>)}</ul>
        </div>
      )}
    </Step>
  );
}

/** Shown once, right after a new brand is registered; then the dashboard opens by itself. */
function Registered({ name, subdomain, onContinue }: { name: string; subdomain: string; onContinue: () => void }) {
  const [left, setLeft] = useState(REDIRECT_SECONDS);
  const go = useRef(onContinue);
  useEffect(() => { go.current = onContinue; }, [onContinue]);
  useEffect(() => {
    if (left <= 0) { go.current(); return; }
    const timer = window.setTimeout(() => setLeft((n) => n - 1), 1000);
    return () => window.clearTimeout(timer);
  }, [left]);
  return (
    <div className="onboarding-page">
      <main className="onboarding-card onboarding-done" aria-labelledby="registered-title">
        <div className="onboarding-tick" aria-hidden="true">✓</div>
        <h1 id="registered-title">{name} is registered</h1>
        <p>Your store's address is <strong>{subdomain}.ecommee.online</strong>. Add your logo, products and delivery details from your dashboard whenever you're ready.</p>
        <p className="muted" role="status">Opening your dashboard in {Math.max(left, 0)} second{left === 1 ? "" : "s"}…</p>
        <button type="button" className="primary" onClick={onContinue}>Go to my dashboard</button>
      </main>
    </div>
  );
}
