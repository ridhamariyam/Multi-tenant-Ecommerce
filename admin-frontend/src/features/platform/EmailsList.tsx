import { Link } from "react-router-dom";
import { listEmails } from "../../api/clients";
import { useApi } from "../../hooks/useApi";

const KIND: Record<string, string> = {
  "ready-for-review": "Ready for review",
  "merchant-invite": "Choose your password",
  "merchant-password-reset": "Password reset",
  "account-created": "Welcome",
  "payment-received": "Payment receipt",
  "plan-cancelled": "Plan cancelled",
  "pack-receipt": "Pack receipt",
  "smtp-check": "Test email",
  "plan-cancelled-team": "Plan cancelled (team)",
  "monthly-summary": "Monthly summary",
  "new-order": "New order",
  "order-limit-80": "Orders nearly at limit",
  "payment-overdue": "Payment overdue",
  "renewal-due": "Renewal due",
  "trial-ending": "Trial ending",
};
const STATUS: Record<string, { label: string; tone: string }> = {
  SENT: { label: "Sent", tone: "ok" },
  PENDING: { label: "Waiting to send", tone: "warn" },
  FAILED: { label: "Failed", tone: "bad" },
  SKIPPED: { label: "Not sent (held back)", tone: "info" },
};
const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

/** What Ecommee emailed, newest first: subject, to whom, sent or not. Never the email's body. */
export default function EmailsList({ tenantId }: { tenantId?: string }) {
  const emails = useApi(() => listEmails(tenantId), [tenantId]);
  if (emails.error) return <div className="status status-error" role="alert">{emails.error}</div>;
  if (!emails.data) return <p className="muted">Loading emails…</p>;
  if (emails.data.length === 0) return <p className="muted">No emails yet.</p>;
  return (
    <ul className="sa-emails" aria-label="Emails">
      {emails.data.map((e) => {
        const st = STATUS[e.status] ?? { label: e.status, tone: "info" };
        return (
          <li key={e.id} className="panel">
            <div className="sa-email-top">
              <strong>{e.subject}</strong>
              <span className={`sa-pill sa-pill-${st.tone}`}>{st.label}</span>
            </div>
            <span className="muted">
              {KIND[e.kind] ?? e.kind} · to {e.to_address}
              {!tenantId && e.client && e.tenant_id && <> · <Link to={`/clients/${e.tenant_id}`}>{e.client}</Link></>}
            </span>
            <span className="muted">{e.sent_at ? `Sent ${when(e.sent_at)}` : `Queued ${when(e.created_at)}`}{e.status === "FAILED" && e.last_error ? ` · ${e.last_error}` : ""}</span>
          </li>
        );
      })}
    </ul>
  );
}
