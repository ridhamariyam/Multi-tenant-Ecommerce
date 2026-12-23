import { useState } from "react";
import type { FormEvent } from "react";
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { mySales } from "../api/clients";
import { listMyBrands, registerBrand } from "../api/platform";
import { useAuth } from "../auth/AuthContext";
import SupportWhatsApp from "../components/common/SupportWhatsApp";
import { useFlag } from "../flags/FlagsContext";
import { useApi } from "../hooks/useApi";
import type { BrandMembership } from "../types/platform";
import { forgetReferral, partnerCode, referralCode } from "../features/referrals/referralCode";
import "./brands.css";
import EcommeeLogo from "../components/common/EcommeeLogo";
import StoreMark from "../components/common/StoreMark";

const SUBDOMAIN = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;
const ROLE_LABELS: Record<string, string> = {
  OWNER: "Owner",
  ADMIN: "Admin",
  PRODUCT_MANAGER: "Product manager",
  ORDER_MANAGER: "Order manager",
};

const suggestSubdomain = (name: string) =>
  name.toLowerCase().normalize("NFKD").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40);

/** The merchant's brands: open one, or create a new brand with its store. */
function Brands() {
  const { merchant, checking, openBrand, logout } = useAuth();
  const signupOpen = useFlag("public_signup");
  const navigate = useNavigate();
  const welcome = (useLocation().state as { welcome?: boolean } | null)?.welcome;
  const brands = useApi(() => listMyBrands(), [merchant?.id]);
  // A salesperson's login: a link to their sales dashboard (their only page when they have no store).
  const sales = useApi(() => (merchant ? mySales() : Promise.resolve(null as never)), [merchant?.id]);
  const [opening, setOpening] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  if (checking) return <div className="state">Checking your session…</div>;
  if (!merchant) return <Navigate to="/signin" replace />;

  async function open(brandId: string, token?: string) {
    setOpening(brandId);
    setError(null);
    try {
      await openBrand(brandId, token);
      navigate("/", { replace: true });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setOpening(null);
    }
  }

  const list = brands.data ?? [];
  if (sales.data && brands.data !== null && list.length === 0) return <Navigate to="/sales" replace />;
  const firstRun = brands.data !== null && list.length === 0;
  // Basic includes one store: its owner can't add another brand.
  const ownsBasic = list.some((m) => m.basic && m.role === "OWNER");

  return (
    <div className="brands-page">
      <header className="brands-header">
        <div className="login-wordmark"><EcommeeLogo /></div>
        <div className="brands-account">
          {merchant.is_platform_admin && <a href="/superadmin">Platform admin</a>}
          {sales.data && <Link to="/sales">Sales dashboard</Link>}
          <span className="muted">{merchant.name ?? merchant.email}</span>
          <button type="button" onClick={() => logout()}>Sign out</button>
        </div>
      </header>

      <main className="brands-main">
        <h1>{firstRun ? (welcome ? "Welcome to Ecommee" : "Create your first brand") : "Your brands"}</h1>
        <p className="muted">
          {firstRun
            ? "A brand gets its own store, products, orders, customers and team."
            : "Choose a brand to manage. Each brand's data is kept separate."}
        </p>
        {error && <div className="status status-error" role="alert">{error}</div>}
        {brands.error && <div className="status status-error" role="alert">{brands.error}</div>}
        {brands.loading && !brands.data && <div className="state">Loading your brands…</div>}

        {list.length > 0 && (
          <ul className="brand-cards">
            {list.map((m) => (
              <BrandCard key={m.brand.id} membership={m} busy={opening === m.brand.id} disabled={!!opening} onOpen={() => open(m.brand.id)} />
            ))}
          </ul>
        )}

        {/* Sign-up closed: only a first store, for someone who had already started. Another one comes through a private link. */}
        {brands.data !== null && !ownsBasic && (signupOpen || firstRun) && <CreateBrand open={firstRun} onCreated={(id, token) => open(id, token)} />}
        {ownsBasic && signupOpen && <p className="muted">Basic includes one store.</p>}
        {list.length > 0 && !signupOpen && (
          <p className="muted">Want another store? <SupportWhatsApp className="btn" label="Talk to us on WhatsApp" message="Hi Ecommee, I would like another store." /></p>
        )}
      </main>
    </div>
  );
}

function BrandCard({ membership, busy, disabled, onOpen }: { membership: BrandMembership; busy: boolean; disabled: boolean; onOpen: () => void }) {
  const { brand, store, role } = membership;
  const suspended = brand.status !== "ACTIVE";
  return (
    <li className="brand-card">
      <StoreMark className="brand-card-mark" name={store?.name || brand.name} iconUrl={store?.favicon_url} logoUrl={store?.logo_url} color={store?.primary_color} />
      <div className="brand-card-body">
        <strong>{brand.name}</strong>
        <span className="muted">{ROLE_LABELS[role] ?? role}</span>
        {store && (
          <span className="brand-card-store">
            <span className={`badge ${store.published ? "badge-ok" : "badge-warn"}`}>{store.published ? "Live" : "Not published"}</span>
            <a href={store.url} target="_blank" rel="noreferrer">{store.url.replace(/^https?:\/\//, "")}</a>
          </span>
        )}
        {suspended && <span className="badge badge-bad">Suspended</span>}
      </div>
      <button type="button" className="primary" onClick={onOpen} disabled={disabled || suspended}>
        {busy ? "Opening…" : "Manage"}
      </button>
    </li>
  );
}

function CreateBrand({ open, onCreated }: { open: boolean; onCreated: (brandId: string, token: string) => void }) {
  // A store name brought from the Ecommee website's "Try Basic" preview.
  const suggested = (useSearchParams()[0].get("store") ?? "").trim().slice(0, 100);
  const [expanded, setExpanded] = useState(open || suggested !== "");
  const [name, setName] = useState(suggested);
  const [subdomain, setSubdomain] = useState("");
  const [touched, setTouched] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const effectiveSubdomain = touched ? subdomain : suggestSubdomain(name);

  if (!expanded) {
    return (
      <button type="button" className="brand-add" onClick={() => setExpanded(true)}>
        + Create another brand
      </button>
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const local: Record<string, string> = {};
    if (!name.trim()) local.name = "Enter the brand's name.";
    if (effectiveSubdomain && !SUBDOMAIN.test(effectiveSubdomain)) {
      local.subdomain = "Use lowercase letters, numbers and hyphens (not at the start or end).";
    }
    setErrors(local);
    if (Object.keys(local).length) return;
    setBusy(true);
    setError(null);
    try {
      const ref = referralCode();
      const partner = partnerCode();
      const created = await registerBrand({
        ...(partner ? { partner_code: partner } : {}),
        name: name.trim(),
        ...(effectiveSubdomain.length >= 2 ? { subdomain: effectiveSubdomain } : {}),
        ...(ref ? { referral_code: ref } : {}),
      });
      forgetReferral();
      onCreated(created.data.brand.id, created.data.token.access_token);
    } catch (e) {
      if (e instanceof ApiError && e.details.length) {
        setErrors(Object.fromEntries(e.details.filter((d) => d.field).map((d) => [String(d.field).split(".").pop(), d.message])));
      }
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  }

  return (
    <form className="panel form brand-create" onSubmit={submit} noValidate>
      <h2>New brand</h2>
      <label className="field">
        <span className="field-label">Brand name</span>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={150} aria-invalid={!!errors.name} autoFocus={open} />
        {errors.name && <span className="field-error" role="alert">{errors.name}</span>}
      </label>
      <div className="field">
        <label className="field-label" htmlFor="brand-subdomain">Store address</label>
        <span className="brand-subdomain">
          <input
            id="brand-subdomain"
            value={effectiveSubdomain}
            onChange={(e) => { setTouched(true); setSubdomain(e.target.value.toLowerCase()); }}
            maxLength={63}
            aria-invalid={!!errors.subdomain}
            aria-describedby="subdomain-hint"
          />
          <span className="muted" aria-hidden="true">.{process.env.NEXT_PUBLIC_PLATFORM_ROOT_DOMAIN || "localhost"}</span>
        </span>
        <span id="subdomain-hint" className="field-hint">You can connect your own domain later.</span>
        {errors.subdomain && <span className="field-error" role="alert">{errors.subdomain}</span>}
      </div>
      {error && <div className="status status-error" role="alert">{error}</div>}
      <div className="brand-create-actions">
        <button className="primary" type="submit" disabled={busy}>{busy ? "Creating…" : "Create brand"}</button>
        {!open && <button type="button" onClick={() => setExpanded(false)} disabled={busy}>Cancel</button>}
      </div>
    </form>
  );
}

export default Brands;
