import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { checkCode, finishPartnerSetup, loginPartner, partnerSignedIn, registerPartner } from "../../api/partner";
import AuthShell from "../ecommee-auth/AuthShell";
import "./partner.css";

const POINTS = [
  "Free to join: no fee, no target",
  "Earn when a business you bring pays for Ecommee",
  "See every customer, earning and payout in one place",
];

function fieldErrors(e: unknown): Record<string, string> {
  if (!(e instanceof ApiError)) return {};
  return Object.fromEntries(e.details.filter((d) => d.field).map((d) => [String(d.field).split(".").pop(), d.message]));
}

export function PartnerRegister() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const invite = (params.get("invite") ?? "").trim().toUpperCase();
  const [inviter, setInviter] = useState<string | null>(null);
  const [inviteBad, setInviteBad] = useState(false);
  const [form, setForm] = useState({ name: "", email: "", phone: "", city: "", password: "" });
  const [terms, setTerms] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!invite) return;
    let live = true;
    checkCode(invite)
      .then((r) => { if (live) { setInviter(r.valid ? r.partner ?? null : null); setInviteBad(!r.valid); } })
      .catch(() => { if (live) setInviteBad(true); });
    return () => { live = false; };
  }, [invite]);

  if (partnerSignedIn()) return <Navigate to="/partner" replace />;
  const set = (key: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [key]: e.target.value });

  async function submit(event: FormEvent) {
    event.preventDefault();
    const local: Record<string, string> = {};
    if (form.name.trim().length < 2) local.name = "Enter your full name.";
    if (!/^\S+@\S+\.\S+$/.test(form.email.trim())) local.email = "Enter a valid email.";
    if (form.password.length < 8) local.password = "Use at least 8 characters.";
    if (!terms) local.terms = "Read and accept the partner terms to continue.";
    setErrors(local);
    if (Object.keys(local).length) return;
    setBusy(true);
    setError(null);
    try {
      await registerPartner({
        name: form.name.trim(), email: form.email.trim(), password: form.password, accept_terms: true,
        ...(form.phone.trim() ? { phone: form.phone.trim() } : {}), ...(form.city.trim() ? { city: form.city.trim() } : {}),
        ...(invite && !inviteBad ? { invite_code: invite } : {}),
      });
      navigate("/partner", { replace: true });
    } catch (e) {
      setErrors(fieldErrors(e));
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Become an Ecommee partner."
      lead="Introduce local businesses to Ecommee and earn from the plans they pay for. Earnings depend on the customers you bring; nothing is guaranteed."
      points={POINTS}
      aside={<>Already a partner? <Link to="/partner/login">Log in</Link></>}
    >
      <form className="eauth-card" onSubmit={submit} noValidate>
        <div>
          <h1>Join as a partner</h1>
          <p className="muted">Free. We check every new partner before earnings can be paid.</p>
        </div>
        {invite && inviter && <div className="notice">Invited by <strong>{inviter}</strong> · code {invite}</div>}
        {invite && inviteBad && (
          <div className="notice">That invitation can't be used (the code is wrong or its partner has no places left). You can still join without it.</div>
        )}
        <Field label="Full name" error={errors.name}><input value={form.name} onChange={set("name")} autoComplete="name" /></Field>
        <Field label="Email" error={errors.email}><input type="email" value={form.email} onChange={set("email")} autoComplete="email" /></Field>
        <div className="pp-two">
          <Field label="Phone (optional)" error={errors.phone}><input type="tel" value={form.phone} onChange={set("phone")} autoComplete="tel" /></Field>
          <Field label="City (optional)" error={errors.city}><input value={form.city} onChange={set("city")} autoComplete="address-level2" /></Field>
        </div>
        <Field label="Password" error={errors.password}><input type="password" value={form.password} onChange={set("password")} autoComplete="new-password" /></Field>
        <label className="pp-check">
          <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} />
          <span>
            I have read the <Link to="/partner/terms" target="_blank">partner terms</Link>.
            I understand earnings are not guaranteed and come only from customers' verified payments.
          </span>
        </label>
        {errors.terms && <span className="field-error">{errors.terms}</span>}
        {error && <div className="status status-error" role="alert">{error}</div>}
        <button className="primary eauth-submit" type="submit" disabled={busy}>{busy ? "Creating your account…" : "Create partner account"}</button>
      </form>
    </AuthShell>
  );
}

export function PartnerLogin() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (partnerSignedIn()) return <Navigate to="/partner" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!email.trim() || !password) { setError("Enter your email and password."); return; }
    setBusy(true);
    setError(null);
    try {
      await loginPartner(email.trim(), password);
      navigate("/partner", { replace: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Partner portal."
      lead="Your links, customers, earnings and payouts."
      points={POINTS}
      aside={<>New partner? <Link to="/partner/register">Join free</Link></>}
    >
      <form className="eauth-card" onSubmit={submit} noValidate>
        <div>
          <h1>Partner log in</h1>
          <p className="muted">Running a store? <Link to="/signin">Log in to your store</Link> instead.</p>
        </div>
        <Field label="Email"><input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" /></Field>
        <Field label="Password"><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" /></Field>
        {error && <div className="status status-error" role="alert">{error}</div>}
        <button className="primary eauth-submit" type="submit" disabled={busy}>{busy ? "Logging in…" : "Log in"}</button>
      </form>
    </AuthShell>
  );
}

/** A partner the Ecommee team added: choose a password and accept the terms, from the emailed link (works once). */
export function PartnerSetup() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [terms, setTerms] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const local: Record<string, string> = {};
    if (password.length < 8) local.password = "Use at least 8 characters.";
    if (!terms) local.terms = "Read and accept the partner terms to continue.";
    setErrors(local);
    if (Object.keys(local).length) return;
    setBusy(true);
    setError(null);
    try {
      await finishPartnerSetup(token, password);
      navigate("/partner", { replace: true });
    } catch (e) {
      setErrors(fieldErrors(e));
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthShell
      title="Welcome, partner."
      lead="The Ecommee team has added you as a partner. Choose your password to open your partner portal."
      points={POINTS}
      aside={<>Already set up? <Link to="/partner/login">Log in</Link></>}
    >
      <form className="eauth-card" onSubmit={submit} noValidate>
        <div>
          <h1>Choose your password</h1>
          <p className="muted">This link works once, for 7 days.</p>
        </div>
        {!token && <div className="status status-error" role="alert">This link is incomplete. Open the link from your email again, or ask us for a new one.</div>}
        <Field label="Password" error={errors.password}><input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" /></Field>
        <label className="pp-check">
          <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} />
          <span>
            I have read the <Link to="/partner/terms" target="_blank">partner terms</Link>.
            I understand earnings are not guaranteed and come only from customers' verified payments.
          </span>
        </label>
        {errors.terms && <span className="field-error">{errors.terms}</span>}
        {error && <div className="status status-error" role="alert">{error}</div>}
        <button className="primary eauth-submit" type="submit" disabled={busy || !token}>{busy ? "Saving…" : "Save and open my portal"}</button>
      </form>
    </AuthShell>
  );
}

export function Field({ label, error, hint, children }: { label: string; error?: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && !error && <span className="field-hint">{hint}</span>}
      {error && <span className="field-error">{error}</span>}
    </label>
  );
}
