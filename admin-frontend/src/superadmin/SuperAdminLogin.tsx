import { useState } from "react";
import type { FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { ApiError } from "../api/client";
import { TWO_STEP_REQUIRED } from "../api/platform";
import { TwoStepCodeField } from "../features/platform/TwoStep";

/** A plain email + password form for platform operators only. */
export default function SuperAdminLogin() {
  const { merchant, checking, merchantLogin, logout, notice } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (checking) return <div className="state">Checking your session…</div>;
  if (merchant?.is_platform_admin) return <Navigate to="/" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!email.trim() || !password) {
      setError("Enter your email and password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await merchantLogin(email.trim(), password, needsCode ? code : undefined);
      navigate("/", { replace: true });
    } catch (e) {
      if (e instanceof ApiError && e.code === TWO_STEP_REQUIRED) {
        setNeedsCode(true);
        setError(null);
        return;
      }
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-page">
      <main className="login-brand">
        <form className="login-card form" onSubmit={submit} noValidate>
          <div className="login-wordmark"><span className="brand-name">Ecommee</span><span className="brand-caption">SUPER ADMIN</span></div>
          <div className="login-heading">
            <h2>Sign in</h2>
          </div>
          {notice && <div className="notice">{notice}</div>}
          {merchant && !merchant.is_platform_admin && (
            <div className="status status-error" role="alert">
              {merchant.email} is not a super admin.{" "}
              <button type="button" className="link" onClick={() => logout()}>Sign out</button>
            </div>
          )}
          <label className="field">
            <span className="field-label">Email</span>
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" />
          </label>
          <label className="field">
            <span className="field-label">Password</span>
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          </label>
          {needsCode && <TwoStepCodeField value={code} onChange={setCode} autoFocus />}
          {error && <div className="status status-error" role="alert">{error}</div>}
          <button className="primary login-submit" type="submit" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </button>
        </form>
      </main>
    </div>
  );
}
