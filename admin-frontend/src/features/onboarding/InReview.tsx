import { Link } from "react-router-dom";
import SupportWhatsApp from "../../components/common/SupportWhatsApp";
import { useAuth } from "../../auth/AuthContext";
import type { Application } from "../../api/onboarding";
import "./onboarding.css";

/** The page a client sees after sending their details, and every time they sign in until the store is live. */
export default function InReview({ application }: { application: Application }) {
  const { logout } = useAuth();
  const changes = application.status === "CHANGES_REQUESTED";
  return (
    <div className="onboarding-page">
      <main className="onboarding-card onboarding-done" aria-labelledby="in-review-title">
        <div className="onboarding-tick" aria-hidden="true">{changes ? "!" : "✓"}</div>
        {changes ? (
          <>
            <h1 id="in-review-title">A few changes needed</h1>
            {application.review_note && <p className="onboarding-note">{application.review_note}</p>}
            <Link className="btn primary" to="/start">Fix my details</Link>
          </>
        ) : (
          <>
            <h1 id="in-review-title">Your brand is registered</h1>
            <p>It's in review and we're making your store live. Please wait — we'll message you on WhatsApp. Come back later.</p>
            <p className="muted">Questions? <SupportWhatsApp className="btn" /></p>
          </>
        )}
        <button type="button" className="link" onClick={() => logout()}>Sign out</button>
      </main>
    </div>
  );
}
