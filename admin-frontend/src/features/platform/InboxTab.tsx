import { useState } from "react";
import { listNotifications, notificationDone } from "../../api/clients";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";

const when = (iso: string) => new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

/** The team's inbox: Razorpay help, domain requests, change requests, missed payments, order-limit warnings. */
export default function InboxTab() {
  const [status, setStatus] = useState<"OPEN" | "DONE" | "ALL">("OPEN");
  const notes = useApi(() => listNotifications(status), [status]);
  const action = useAction();
  return (
    <section aria-label="Inbox" className="platform-inbox">
      <div className="tabs" role="tablist" aria-label="Inbox filter">
        {(["OPEN", "DONE", "ALL"] as const).map((s) => (
          <button key={s} type="button" role="tab" aria-selected={status === s} className={status === s ? "active" : ""} onClick={() => setStatus(s)}>
            {s === "OPEN" ? "Open" : s === "DONE" ? "Done" : "All"}
          </button>
        ))}
      </div>
      <StatusMessage status={action.status} />
      {notes.error && <div className="status status-error" role="alert">{notes.error}</div>}
      {notes.data && notes.data.length === 0 && <p className="muted">Nothing here.</p>}
      {notes.data && notes.data.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">When</th><th scope="col">Type</th><th scope="col">Client</th><th scope="col">What</th><th scope="col" aria-label="Actions" /></tr></thead>
            <tbody>
              {notes.data.map((n) => (
                <tr key={n.id}>
                  <td>{when(n.created_at)}</td>
                  <td>{n.kind_label}</td>
                  <td>{n.client ?? "—"}</td>
                  <td><strong>{n.title}</strong>{n.body && <div className="muted platform-note-body">{n.body}</div>}</td>
                  <td>
                    {n.status === "OPEN" ? (
                      <button className="btn" disabled={action.busy} onClick={async () => {
                        await action.run(() => notificationDone(n.id), null, "Could not update");
                        notes.reload();
                      }}>Done</button>
                    ) : <span className="muted">Done{n.resolved_by ? ` by ${n.resolved_by}` : ""}</span>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
