import type { SalesOverview } from "../../api/clients";

export const STAGE_LABELS: Record<string, string> = {
  REGISTERED: "Registered",
  SETUP_FEE_PAID: "Setup fee paid",
  IN_SETUP: "Being set up",
  REVIEW: "Ready for review",
  FIRST_PAYMENT: "First month paid",
  LIVE: "Live",
};
export const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN")}`;
const day = (iso: string | null) => (iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "—");
const monthName = (key: string) => new Date(`${key}-01T00:00:00`).toLocaleDateString("en-IN", { month: "long", year: "numeric" });

/** A salesperson's clients and commission: the same view for them and for the team. */
export default function SalesOverviewView({ data, teamView = false }: { data: SalesOverview; teamView?: boolean }) {
  const live = data.clients.filter((c) => c.stage === "LIVE").length;
  const earning = data.clients.filter((c) => c.commission_until && new Date(c.commission_until) > new Date()).length;
  return (
    <div className="sales-view">
      <dl className="sales-facts">
        <div className="panel"><dt>This month</dt><dd>{rupees(data.total_this_month)}</dd></div>
        <div className="panel"><dt>Clients</dt><dd>{data.clients.length}</dd></div>
        <div className="panel"><dt>Live stores</dt><dd>{live}</dd></div>
        <div className="panel"><dt>Earning commission</dt><dd>{earning}</dd></div>
      </dl>

      <section className="panel sales-block" aria-label={teamView ? "Their clients" : "Your clients"}>
        <h2>{teamView ? "Their clients" : "Your clients"}</h2>
        {data.clients.length === 0 ? (
          <p className="muted">{teamView ? "No clients yet. Pick this salesperson on a client's Setup tab." : "No clients yet. Clients you bring show here once the Ecommee team adds them."}</p>
        ) : (
          <ul className="sales-list">
            {data.clients.map((c) => (
              <li key={c.tenant_id}>
                <div className="sales-row-top">
                  <strong>{c.name}</strong>
                  <span className={`sa-pill ${c.stage === "LIVE" ? "sa-pill-ok" : "sa-pill-info"}`}>{STAGE_LABELS[c.stage] ?? c.stage}</span>
                </div>
                {c.store_url && <a href={c.store_url} target="_blank" rel="noreferrer" className="sales-link">{c.store_url.replace(/^https?:\/\//, "")}</a>}
                <span className="muted">
                  {c.commission_on_hold
                    ? "Commission to be decided"
                    : c.first_paid_at
                    ? `First paid ${day(c.first_paid_at)} · ${rupees(c.commission)} a payment until ${day(c.commission_until)}`
                    : `Not paid yet · ${rupees(c.commission)} a payment for 12 months once they pay`}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel sales-block" aria-label="Commission by month">
        <h2>Commission by month</h2>
        <ul className="sales-list">
          {data.months.map((m) => (
            <li key={m.month} className="sales-month">
              <span>{monthName(m.month)}</span>
              <span className="muted">{m.payments} {m.payments === 1 ? "payment" : "payments"}</span>
              <strong>{rupees(m.total)}</strong>
            </li>
          ))}
        </ul>
        {data.this_month.length > 0 && (
          <>
            <h3>This month's payments</h3>
            <ul className="sales-list">
              {data.this_month.map((l) => (
                <li key={l.payment_id} className="sales-month">
                  <span>{l.client}</span>
                  <span className="muted">{day(l.paid_at)}</span>
                  <strong>{rupees(l.commission)}</strong>
                </li>
              ))}
            </ul>
          </>
        )}
        <p className="muted">You earn a fixed amount on every payment a client makes in its first 12 months, counted from its first payment. The Ecommee team pays commission each month.</p>
      </section>
    </div>
  );
}
