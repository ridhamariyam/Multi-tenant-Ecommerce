import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import type { LoginRole } from "../api/auth";
import { ApiError, STOREFRONT_ORIGIN } from "../api/client";
import { TWO_STEP_REQUIRED } from "../api/platform";
import { TwoStepCodeField } from "../features/platform/TwoStep";
import { useAuth } from "../auth/AuthContext";
import { useFlag } from "../flags/FlagsContext";
import AuthShell from "../features/ecommee-auth/AuthShell";

type Mode = "merchant" | LoginRole;

const MODES: { key: Mode; label: string }[] = [
  { key: "merchant", label: "Merchant" },
  { key: "admin", label: "Store admin" },
  { key: "staff", label: "Staff" },
];

function Login() {
  const { user, merchant, login, merchantLogin, notice } = useAuth();
  const signupOpen = useFlag("public_signup");
  const navigate = useNavigate();
  const location = useLocation();
  const [mode, setMode] = useState<Mode>("merchant");
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [code, setCode] = useState("");
  const [needsCode, setNeedsCode] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const from = (location.state as { from?: string } | null)?.from ?? "/";
  if (user) return <Navigate to={from} replace />;
  if (merchant) return <Navigate to="/brands" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!identifier.trim() || !password) {
      setError(mode === "merchant" ? "Enter your email and password." : "Enter your email or phone and password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (mode === "merchant") {
        await merchantLogin(identifier.trim(), password, needsCode ? code : undefined);
        navigate("/brands", { replace: true });
      } else {
        await login(mode, identifier.trim(), password);
        navigate(from, { replace: true });
      }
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
    <AuthShell
      title="Welcome back."
      lead="Log in to see if your store is live, get updates from our team, and run your store."
      points={["See your store's progress, from setup to live", "Orders, products and payments in one place", "Help on WhatsApp in Malayalam or English"]}
      aside={signupOpen ? <>New to Ecommee? <Link to="/start">Sign up</Link></> : undefined}
    >
      <form className="eauth-card" onSubmit={submit} noValidate>
        <div>
          <h1>Log in</h1>
          <p className="muted">
            {mode === "merchant"
              ? "One account for every store you run on Ecommee."
              : "Use the email or phone and password your store gave you."}
          </p>
        </div>
        {notice && <div className="notice">{notice}</div>}
        <div className="eauth-tabs" role="tablist" aria-label="Account type">
          {MODES.map((m) => (
            <button type="button" key={m.key} role="tab" aria-selected={mode === m.key} onClick={() => { setMode(m.key); setError(null); }}>
              {m.label}
            </button>
          ))}
        </div>
        <label className="field">
          <span className="field-label">{mode === "merchant" ? "Email" : "Email or phone"}</span>
          <input
            value={identifier}
            onChange={(e) => setIdentifier(e.target.value)}
            autoComplete="username"
            type={mode === "merchant" ? "email" : "text"}
            placeholder="you@yourbrand.com"
          />
        </label>
        <label className="field">
          <span className="field-label">Password</span>
          <div className="pw-wrap">
            <input
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
            />
            <button
              type="button"
              className="pw-reveal"
              onClick={() => setShowPassword((v) => !v)}
              aria-pressed={showPassword}
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? "Hide" : "Show"}
            </button>
          </div>
        </label>
        {mode === "merchant" && needsCode && <TwoStepCodeField value={code} onChange={setCode} autoFocus />}
        {error && <div className="status status-error" role="alert">{error}</div>}
        <button className="primary eauth-submit" type="submit" disabled={busy}>
          {busy ? "Logging in…" : "Log in"}
        </button>
        {mode === "merchant" && (
          <p className="eauth-foot">
            <Link to="/forgot-password">Forgot password?</Link>
          </p>
        )}
        {mode === "merchant" && signupOpen && (
          <p className="eauth-foot">
            New business? <Link to="/start">Sign up and start your store</Link>
          </p>
        )}
        {STOREFRONT_ORIGIN && (
          <p className="eauth-foot">
            Shopping with us? <a href={STOREFRONT_ORIGIN}>Sign in on the store</a>
          </p>
        )}
      </form>
    </AuthShell>
  );
}

export default Login;
