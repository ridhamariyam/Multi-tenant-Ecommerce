import { useState } from "react";
import type { FormEvent } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { changePassword } from "../api/platform";
import { downloadAllData } from "../api/dataExport";
import StatusMessage from "../components/common/StatusMessage";
import { useAction } from "../hooks/useAction";
import { useAuth } from "../auth/AuthContext";
import { P } from "../auth/permissions";
import PageHeader from "../components/common/PageHeader";
import type { GuidanceControls } from "../components/guidance/guidanceConfig";
import ContextualGuidance from "../components/guidance/ContextualGuidance";
import { isBasic } from "../features/billing/basic";
import { usePlanState } from "../features/billing/PlanGate";

export function Profile() {
  const { user, merchant } = useAuth();
  // Signed in with an Ecommee account: its name and phone are the ones to show and edit.
  const name = merchant?.name ?? user?.name;
  const phone = merchant ? merchant.phone : user?.phone;
  return <>
    <PageHeader title="Profile" subtitle="Your Ecommee workspace account" />
    <div className="panel account-panel"><dl className="account-fields">
      <div><dt>Name</dt><dd>{name || "—"}</dd></div>
      <div><dt>Email</dt><dd>{merchant?.email || user?.email || "—"}</dd></div>
      <div><dt>Phone</dt><dd>{phone || "—"}</dd></div>
      {user && <div><dt>Role</dt><dd>{user.role}</dd></div>}
    </dl></div>
    {merchant && <EditProfile key={merchant.id} name={merchant.name ?? ""} phone={merchant.phone ?? ""} />}
    <ChangePassword />
  </>;
}

function EditProfile({ name, phone }: { name: string; phone: string }) {
  const { saveProfile } = useAuth();
  const [form, setForm] = useState({ name, phone });
  const action = useAction();
  const changed = form.name.trim() !== name || form.phone.trim() !== phone;
  async function submit(e: FormEvent) {
    e.preventDefault();
    await action.run(
      () => saveProfile({ name: form.name.trim(), phone: form.phone.trim() || null }),
      "Profile saved.",
      "Could not save your profile",
    );
  }
  return (
    <section className="panel account-panel" aria-labelledby="edit-profile-title">
      <h3 id="edit-profile-title">Edit profile</h3>
      <form className="form" onSubmit={submit}>
        <label className="field">
          <span className="field-label">Name</span>
          <input autoComplete="name" value={form.name} required maxLength={150}
            onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </label>
        <label className="field">
          <span className="field-label">Phone (WhatsApp)</span>
          <input type="tel" autoComplete="tel" value={form.phone} maxLength={20} placeholder="+91 90000 00000"
            onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        </label>
        <StatusMessage status={action.status} />
        <button className="primary" disabled={action.busy || !changed || !form.name.trim()}>Save profile</button>
      </form>
    </section>
  );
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
  const { billing } = usePlanState();
  const { preference, setEnabled, resetDismissed } = useOutletContext<GuidanceControls>();
  const destinations = [
    { label: "Website settings", to: "/cms", permission: P.cmsView },
    { label: "Delivery", to: "/delivery", permission: P.settingsView },
    { label: "GST & invoicing", to: "/gst", permission: P.settingsView },
    { label: "Integrations", to: "/integrations", permission: P.settingsView },
  ].filter((item) => can(item.permission));
  if (isBasic(billing)) return <BasicSettings isAdmin={isAdmin} canManage={can(P.settingsView)} />;
  return <>
    <PageHeader title="Settings" subtitle="Manage your Ecommee workspace" />
    <div className="panel account-panel"><div className="account-settings-links">
      <Link to="/profile">Your profile <span aria-hidden="true">↗</span></Link>
      {destinations.map((item) => <Link key={item.to} to={item.to}>{item.label}<span aria-hidden="true">↗</span></Link>)}
      {isAdmin && <Link to="/staff">Staff & permissions <span aria-hidden="true">↗</span></Link>}
    </div></div>
    {isAdmin && <DownloadData />}
    {/* Basic keeps Settings short: no page-hints panel. */}
    {!isBasic(billing) && <section className="panel account-panel guidance-settings" aria-labelledby="guidance-settings-title">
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
    </section>}
  </>;
}

/**
 * Basic: only what a Basic store uses, each with one line saying what it is. No GST (it is a
 * per-store switch the team sets, never on Basic), integrations, staff or page-hint settings.
 */
function BasicSettings({ isAdmin, canManage }: { isAdmin: boolean; canManage: boolean }) {
  const items = [
    { to: "/store", title: "Store name, address and logo", text: "What your store is called and where shoppers find it.", show: canManage },
    { to: "/online-payments", title: "Get paid online (Razorpay)", text: "Connect your Razorpay account so shoppers can pay by UPI or card.", show: canManage },
    { to: "/delivery", title: "Delivery charges", text: "What shoppers pay for delivery.", show: canManage },
    { to: "/profile", title: "Your password and profile", text: "Your name, WhatsApp number and password.", show: true },
  ].filter((item) => item.show);
  return <>
    <PageHeader title="Settings" subtitle="Your store's settings" />
    <nav className="panel account-panel basic-settings" aria-label="Settings">
      {items.map((item) => (
        <Link key={item.to} to={item.to} className="basic-settings-item">
          <span><strong>{item.title}</strong><small>{item.text}</small></span>
          <span aria-hidden="true">›</span>
        </Link>
      ))}
    </nav>
    {isAdmin && <DownloadData />}
  </>;
}

/** The owner downloads everything the store holds, as one Excel file with a sheet for each kind of record. */
function DownloadData() {
  const action = useAction();
  return (
    <section className="panel account-panel" aria-labelledby="download-data-title">
      <h3 id="download-data-title">Download your data</h3>
      <p className="muted">One Excel file with your orders, products, sizes and stock, categories, payments, customers and reviews.</p>
      <StatusMessage status={action.status} />
      <button type="button" className="primary" disabled={action.busy} onClick={() => action.run(downloadAllData, "Your download has started.", "Could not download your data")}>
        {action.busy ? "Preparing…" : "Download all data"}
      </button>
    </section>
  );
}
