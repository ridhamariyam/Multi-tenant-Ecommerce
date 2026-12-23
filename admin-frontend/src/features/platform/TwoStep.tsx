import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { disableTwoStep, enableTwoStep, getTwoStep, startTwoStep } from "../../api/platform";
import type { TwoStepStatus } from "../../api/platform";

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** The 6-digit code box shown at sign-in once the account has two-step login on. */
export function TwoStepCodeField({ value, onChange, autoFocus = false }: { value: string; onChange: (code: string) => void; autoFocus?: boolean }) {
  return (
    <label className="field">
      <span className="field-label">6-digit code from your authenticator app</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value.replace(/[^0-9]/g, "").slice(0, 6))}
        inputMode="numeric"
        autoComplete="one-time-code"
        pattern="[0-9]{6}"
        maxLength={6}
        autoFocus={autoFocus}
      />
    </label>
  );
}

/** Super admin console: turn two-step login on (app key + first code) or off (password + code). */
export function TwoStepCard({ onEnabled }: { onEnabled?: () => void } = {}) {
  const [status, setStatus] = useState<TwoStepStatus | null>(null);
  const [setup, setSetup] = useState<{ secret: string; otpauth_uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    getTwoStep().then((r) => setStatus(r.data)).catch((e) => setError(message(e)));
  }, []);

  async function act(work: () => Promise<void>) {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      await work();
    } catch (e) {
      setError(message(e));
    } finally {
      setBusy(false);
    }
  }

  const begin = () => act(async () => setSetup((await startTwoStep()).data));
  const confirm = (e: FormEvent) => {
    e.preventDefault();
    void act(async () => {
      setStatus((await enableTwoStep(code)).data);
      setSetup(null);
      setCode("");
      setDone("Two-step login is on. From now on, signing in asks for a code from the app.");
      onEnabled?.();
    });
  };
  const turnOff = (e: FormEvent) => {
    e.preventDefault();
    void act(async () => {
      setStatus((await disableTwoStep(password, code)).data);
      setPassword("");
      setCode("");
      setDone("Two-step login is off.");
    });
  };

  return (
    <div className="card" aria-label="Two-step login">
      <h2>Two-step login</h2>
      {!status && !error && <p className="muted">Loading…</p>}
      {status?.available === false && <p>Off for every super admin. Signing in needs only the email and password.</p>}
      {status && status.available !== false && !status.enabled && !setup && (
        <>
          <p>
            <strong>Off.</strong> {status.required ? "Super admins must turn on two-step login before using the console. " : "Anyone with your password can open this console. "}
            Turn on two-step login so signing in also needs a 6-digit code from an app on your phone (Google Authenticator,
            Microsoft Authenticator or similar).
          </p>
          <button type="button" className="primary" onClick={() => void begin()} disabled={busy}>Turn on two-step login</button>
        </>
      )}
      {status && status.available !== false && !status.enabled && setup && (
        <form className="form" onSubmit={confirm}>
          <ol>
            <li>In your authenticator app, add an account and choose <em>Enter a setup key</em> (or open the link below on your phone).</li>
            <li>Key: <code aria-label="Setup key">{setup.secret.replace(/(.{4})/g, "$1 ").trim()}</code> (time based)</li>
            <li>Type the 6-digit code the app shows for Ecommee.</li>
          </ol>
          <p><a href={setup.otpauth_uri}>Open in authenticator app</a></p>
          <TwoStepCodeField value={code} onChange={setCode} />
          <button className="primary" type="submit" disabled={busy || code.length !== 6}>Confirm and turn on</button>
        </form>
      )}
      {status?.enabled && status.available !== false && status.required && (
        <p>
          <strong>On</strong>{status.enabled_at ? ` since ${new Date(status.enabled_at).toLocaleDateString()}` : ""}. It is required
          for super admins. Lost your phone? The team resets it from the server (<code>platform_admin reset-two-step</code>),
          then you set it up again.
        </p>
      )}
      {status?.enabled && status.available !== false && !status.required && (
        <form className="form" onSubmit={turnOff}>
          <p>
            <strong>On</strong>{status.enabled_at ? ` since ${new Date(status.enabled_at).toLocaleDateString()}` : ""}. Signing in
            needs a code from your app. Lost your phone? The team resets it from the server
            (<code>platform_admin reset-two-step</code>).
          </p>
          <label className="field">
            <span className="field-label">Password (to turn it off)</span>
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="current-password" />
          </label>
          <TwoStepCodeField value={code} onChange={setCode} />
          <button type="submit" disabled={busy || !password || code.length !== 6}>Turn off two-step login</button>
        </form>
      )}
      {done && <div className="status status-ok" role="status">{done}</div>}
      {error && <div className="status status-error" role="alert">{error}</div>}
    </div>
  );
}
