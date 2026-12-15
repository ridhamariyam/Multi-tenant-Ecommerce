import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link, Navigate } from "react-router-dom";
import { getApplication, isApplication } from "../../api/onboarding";
import type { Application } from "../../api/onboarding";
import { useAuth } from "../../auth/AuthContext";
import InReview from "./InReview";
import "./onboarding.css";

/**
 * Holds a brand that signed up on ecommee.online until the team makes it live:
 * details being reviewed → the in-review page on every console URL; sent back
 * → the sign-up steps. An unfinished sign-up (DRAFT) gets in: the owner can skip
 * the details and look around, and finish them later at /start.
 */
export default function ApplicationGate({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const tenant = user?.tenant_id ?? null;
  const [state, setState] = useState<{ tenant: string | null; app: Application | null } | null>(null);
  useEffect(() => {
    let live = true;
    getApplication()
      .then((r) => live && setState({ tenant, app: isApplication(r.data) ? r.data : null }))
      .catch(() => live && setState({ tenant, app: null }));
    return () => { live = false; };
  }, [tenant]);
  if (!state || state.tenant !== tenant) return <div className="state" role="status">Loading…</div>;
  const app = state.app;
  if (app?.status === "SUBMITTED") return <InReview application={app} />;
  if (app && app.status === "CHANGES_REQUESTED") return <Navigate to="/start" replace />;
  if (app?.status === "DRAFT") {
    return (
      <>
        <div className="onboarding-banner" role="note">
          Your store details aren't finished yet. <Link to="/start">Finish them</Link> when you're ready, and we'll make your store live.
        </div>
        {children}
      </>
    );
  }
  return <>{children}</>;
}
