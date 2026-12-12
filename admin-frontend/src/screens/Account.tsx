import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { changePassword } from "../api/platform";
import StatusMessage from "../components/common/StatusMessage";
import { useAction } from "../hooks/useAction";
import { useAuth } from "../auth/AuthContext";
import { P } from "../auth/permissions";
import PageHeader from "../components/common/PageHeader";
import type { GuidanceControls } from "../components/guidance/guidanceConfig";
import ContextualGuidance from "../components/guidance/ContextualGuidance";

export function Profile() {
  const { user } = useAuth();
  return <>
    <PageHeader title="Profile" subtitle="Your Ecomme workspace account" />
    <div className="panel account-panel"><dl className="account-fields">
      <div><dt>Name</dt><dd>{user?.name || "—"}</dd></div>
      <div><dt>Email</dt><dd>{user?.email || "—"}</dd></div>
      <div><dt>Phone</dt><dd>{user?.phone || "—"}</dd></div>
      <div><dt>Role</dt><dd>{user?.role}</dd></div>
    </dl></div>
    <ChangePassword />
  </>;
}

const MIN_PASSWORD = 10; // matches the API (app/merchants/constants.py)

function ChangePassword() {
  const [form, setForm] = useState({ current: "", next: "", again: "" });
  const [problem, setProblem] = useState<string | null>(null);
  const action = useAction();
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (form.next.length < MIN_PASSWORD) return setProblem(`Use at least ${MIN_PASSWORD} characters.`);
    if (form.next !== form.again) return setProblem("The new passwords do not match.");
    setProblem(null);
    const done = await action.run(
      () => changePassword(form.current, form.next),
      "Password changed. You stay signed in here; other devices are signed out.",
      "Could not change the password",
    );
    if (done !== undefined) setForm({ current: "", next: "", again: "" });
  }
  const field = (key: keyof typeof form, label: string, autoComplete: string) => (
    <label className="field">
      <span className="field-label">{label}</span>
      <input type="password" autoComplete={autoComplete} value={form[key]} required
        onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
    </label>
  );
  return (
    <section className="panel account-panel" aria-labelledby="change-password-title">
      <h3 id="change-password-title">Change password</h3>
      <form className="form" onSubmit={submit}>
        {field("current", "Current password", "current-password")}
        {field("next", "New password", "new-password")}
        {field("again", "New password again", "new-password")}
        {problem && <div className="status status-error" role="alert">{problem}</div>}
        <StatusMessage status={action.status} />
        <button className="primary" disabled={action.busy}>Change password</button>
      </form>
    </section>
  );
}

export function Settings() {
  const { can, isAdmin } = useAuth();
  const { preference, setEnabled, resetDismissed } = useOutletContext<GuidanceControls>();
  const destinations = [
    { label: "Website settings", to: "/cms", permission: P.cmsView },
    { label: "Delivery", to: "/delivery", permission: P.settingsView },
    { label: "GST & invoicing", to: "/gst", permission: P.settingsView },
    { label: "Integrations", to: "/integrations", permission: P.settingsView },
  ].filter((item) => can(item.permission));
  return <>
    <PageHeader title="Settings" subtitle="Manage your Ecomme workspace" />
    <div className="panel account-panel"><div className="account-settings-links">
      <Link to="/profile">Your profile <span aria-hidden="true">↗</span></Link>
      {destinations.map((item) => <Link key={item.to} to={item.to}>{item.label}<span aria-hidden="true">↗</span></Link>)}
      {isAdmin && <Link to="/staff">Staff & permissions <span aria-hidden="true">↗</span></Link>}
    </div></div>
    <section className="panel account-panel guidance-settings" aria-labelledby="guidance-settings-title">
      <h3 id="guidance-settings-title">Admin guidance</h3>
      <label className="guidance-toggle">
        <input type="checkbox" checked={preference.enabled} onChange={(event) => setEnabled(event.target.checked)} />
        <span><strong>Show page guidance</strong><small>Show short hints beside controls throughout Admin.</small></span>
      </label>
      <ContextualGuidance dismissible>Turn this off to hide hints on every Admin page. Turning it back on shows them again.</ContextualGuidance>
      <div className="guidance-reset">
        <p>Restore hints you have dismissed on all pages.</p>
        <button type="button" onClick={resetDismissed}>Show guidance again</button>
      </div>
    </section>
  </>;
}
