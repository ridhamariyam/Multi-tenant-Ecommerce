import type { ReactNode } from "react";
import { useFlag } from "../../flags/FlagsContext";
import AuthShell, { SITE_URL } from "../ecommee-auth/AuthShell";

/** The partner pages exist only while the programme is switched on (FEATURE_PARTNERS). */
export default function PartnerGate({ children }: { children: ReactNode }) {
  const on = useFlag("partners");
  if (on === undefined) return <p className="muted" style={{ padding: 24 }} aria-live="polite">Loading…</p>;
  if (on) return <>{children}</>;
  return (
    <AuthShell title="Partner programme." lead="Ecommee's partner programme isn't open yet." points={[]}>
      <div className="eauth-card">
        <h1>Not open yet</h1>
        <p className="muted">We'll announce it on <a href={SITE_URL}>ecommee.online</a> when it opens.</p>
      </div>
    </AuthShell>
  );
}
