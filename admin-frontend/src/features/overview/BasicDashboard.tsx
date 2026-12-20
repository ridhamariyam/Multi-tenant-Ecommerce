import { useState } from "react";
import { Link } from "react-router-dom";
import { getDashboardOverview } from "../../api/dashboard";
import { getPaymentGateway } from "../../api/payments";
import { getReport } from "../../api/reports";
import { useAuth } from "../../auth/AuthContext";
import { P } from "../../auth/permissions";
import { useApi } from "../../hooks/useApi";
import { useElementWidth } from "../../hooks/useElementWidth";
import { utcDate } from "./dashboardData";
import type { SalesReport } from "./dashboardData";
import "./basic-dashboard.css";

interface ProductSale { product_id: string; product_name: string; units_sold: number; net_sales: string }

const rupees = (value: string | number) => `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
const weekday = (iso: string) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" });

/** The last 7 UTC dates, oldest first (the report API works in UTC days). */
export function lastSevenDays(): string[] {
  return Array.from({ length: 7 }, (_, i) => utcDate(6 - i));
}

// Order states in a fixed colour order (categorical slots 1-5, validated; counts are always shown beside them).
const STATUSES = [
  { key: "pending", label: "New", color: "#001462" },
  { key: "processing", label: "Packing", color: "#c9a043" },
  { key: "shipped", label: "Shipped", color: "#5a6fc4" },
  { key: "delivered", label: "Delivered", color: "#167a42" },
  { key: "cancelled", label: "Cancelled", color: "#8c3341" },
] as const;

/** Home on Basic: four big numbers and three small charts, all on one screen. */
export default function BasicDashboard() {
  const { can, merchant, user } = useAuth();
  const days = lastSevenDays();
  const range = { start_date: days[0], end_date: days[6] };
  const overview = useApi(() => getDashboardOverview(), []);
  const sales = useApi(() => getReport<SalesReport>("sales", { ...range, group_by: "day" }), [range.start_date, range.end_date]);
  const best = useApi(() => getReport<ProductSale[]>("sales-by-product", range), [range.start_date, range.end_date]);
  const canPayments = can(P.settingsView);
  const gateway = useApi(() => (canPayments ? getPaymentGateway() : Promise.reject(new Error("no access"))), [canPayments]);
  // Phones show one chart at a time (tabs), so Home fits the screen; wider screens show all three.
  const [view, setView] = useState<"sales" | "status" | "best">("sales");
  const first = (merchant?.name ?? user?.name ?? "").trim().split(/\s+/)[0];
  const d = overview.data;
  const attention = d?.insights?.attention;

  const tiles = d ? [
    { label: "Today's sales", value: rupees(d.insights?.comparison.today_revenue ?? 0), tone: "blue", to: "/orders" },
    { label: "Orders to pack", value: (attention?.new_orders ?? 0) + (attention?.awaiting_packing ?? 0), tone: "orange", to: "/orders" },
    { label: "Products", value: d.products.total, tone: "aqua", to: "/products" },
    { label: "Sizes sold out", value: d.inventory.out_of_stock_count, tone: "pink", to: "/inventory" },
  ] : [];

  return (
    <div className="basic-dashboard">
      <header className="basic-dashboard-head">
        <h2>{first ? `Hello, ${first}` : "Hello"}</h2>
        <p className="muted">Here's how your shop is doing.</p>
      </header>

      {gateway.data && !gateway.data.connected && (
        <section className="basic-razorpay" aria-labelledby="basic-razorpay-title">
          <h3 id="basic-razorpay-title">Accept UPI and card payments</h3>
          <Link className="btn primary" to="/online-payments">Connect Razorpay</Link>
        </section>
      )}

      {overview.error && <div className="status status-error" role="alert">Your numbers couldn't load. <button type="button" className="link" onClick={overview.reload}>Try again</button></div>}
      {overview.loading && !d && <p className="state" role="status">Loading…</p>}
      {d && (
        <ul className="basic-tiles" aria-label="Today at a glance">
          {tiles.map((tile) => (
            <li key={tile.label} className={`basic-tile tone-${tile.tone}`}>
              <Link to={tile.to}>
                <span className="basic-tile-label">{tile.label}</span>
                <strong className="basic-tile-value">{tile.value}</strong>
              </Link>
            </li>
          ))}
        </ul>
      )}

      {/* Sized to fit one screen on every device: no page scroll on Home. */}
      <div className="basic-chart-tabs" role="group" aria-label="Chart">
        {([["sales", "Sales"], ["status", "Orders"], ["best", "Best sellers"]] as const).map(([key, text]) => (
          <button key={key} type="button" aria-pressed={view === key} onClick={() => setView(key)}>{text}</button>
        ))}
      </div>
      <div className="basic-charts" data-view={view}>
        <section className="panel basic-chart basic-chart-sales" data-chart="sales" aria-labelledby="basic-sales-title">
          <h3 id="basic-sales-title">Sales, last 7 days</h3>
          {sales.data ? <SalesBars days={days} report={sales.data} /> : <p className="state">{sales.error ? "Sales couldn't load." : "Loading…"}</p>}
        </section>
        <section className="panel basic-chart" data-chart="status" aria-labelledby="basic-status-title">
          <h3 id="basic-status-title">Orders by status</h3>
          {d ? <StatusBar counts={d.orders} /> : <p className="state">Loading…</p>}
        </section>
        <section className="panel basic-chart basic-chart-best" data-chart="best" aria-labelledby="basic-best-title">
          <h3 id="basic-best-title">Best sellers, last 7 days</h3>
          {best.data ? <BestSellers rows={best.data} /> : <p className="state">{best.error ? "Best sellers couldn't load." : "Loading…"}</p>}
        </section>
      </div>
    </div>
  );
}

function SalesBars({ days, report }: { days: string[]; report: SalesReport }) {
  const byDay = new Map(report.rows.map((row) => [row.period.slice(0, 10), row]));
  const points = days.map((day) => ({ day, revenue: Number(byDay.get(day)?.revenue ?? 0), orders: byDay.get(day)?.orders ?? 0 }));
  const [ref, measured] = useElementWidth<HTMLDivElement>(700);
  const max = Math.max(1, ...points.map((p) => p.revenue));
  // Drawn at the real width and a fixed height, so text stays its normal size on any screen.
  const W = Math.max(260, measured), H = 150, top = 22, bottom = 26, gap = Math.min(18, W / 30);
  const slot = W / points.length;
  const bar = slot - gap;
  const total = points.reduce((sum, p) => sum + p.revenue, 0);
  const peak = points.reduce((a, b) => (b.revenue > a.revenue ? b : a), points[0]);
  return (
    <div ref={ref}>
      <p className="basic-chart-total"><strong>{rupees(total)}</strong> <span className="muted">in 7 days</span></p>
      {total === 0 && <p className="muted basic-chart-empty">No sales yet in the last 7 days. They'll show here day by day.</p>}
      <svg className="basic-bars" width={W} height={total === 0 ? 60 : H} viewBox={`0 ${total === 0 ? H - 60 : 0} ${W} ${total === 0 ? 60 : H}`} role="img" aria-label={`Sales, last 7 days: ${rupees(total)} in total`}>
        <line x1="0" x2={W} y1={H - bottom} y2={H - bottom} className="basic-axis" />
        {points.map((p, i) => {
          const h = p.revenue > 0 ? Math.max(4, ((H - top - bottom) * p.revenue) / max) : 0;
          const x = i * slot + gap / 2;
          const y = H - bottom - h;
          return (
            <g key={p.day} data-day={p.day} className="basic-bar">
              <rect x={i * slot} y={top} width={slot} height={H - top - bottom} fill="transparent">
                <title>{`${weekday(p.day)}: ${rupees(p.revenue)} · ${p.orders} ${p.orders === 1 ? "order" : "orders"}`}</title>
              </rect>
              {h > 0 && <path d={`M${x},${H - bottom} V${y + 4} Q${x},${y} ${x + 4},${y} H${x + bar - 4} Q${x + bar},${y} ${x + bar},${y + 4} V${H - bottom} Z`} />}
              {p === peak && p.revenue > 0 && <text x={x + bar / 2} y={y - 6} textAnchor="middle" className="basic-bar-value">{rupees(p.revenue)}</text>}
              <text x={x + bar / 2} y={H - 8} textAnchor="middle" className="basic-bar-day">{weekday(p.day)}</text>
            </g>
          );
        })}
      </svg>
      {/* Hidden in a div: browsers don't clip a table itself, and its rows would add page height. */}
      <div className="visually-hidden"><table aria-label="Sales, last 7 days">
        <thead><tr><th>Day</th><th>Sales</th><th>Orders</th></tr></thead>
        <tbody>{points.map((p) => <tr key={p.day}><td>{p.day}</td><td>{rupees(p.revenue)}</td><td>{p.orders}</td></tr>)}</tbody>
      </table></div>
    </div>
  );
}

/** Orders by status as one bar split by colour, with each count beside its colour. */
function StatusBar({ counts }: { counts: Record<string, number> }) {
  const rows = STATUSES.map((s) => ({ ...s, count: counts[s.key] ?? 0 }));
  const total = rows.reduce((sum, r) => sum + r.count, 0);
  return (
    <div className="basic-status">
      <p className="basic-chart-total"><strong>{total}</strong> <span className="muted">{total === 1 ? "order" : "orders"}</span></p>
      <div className="basic-status-bar" role="img" aria-label={`${total} orders by status`}>
        {total > 0 && rows.filter((r) => r.count > 0).map((r) => (
          <span key={r.key} style={{ flexGrow: r.count, background: r.color }} title={`${r.label}: ${r.count}`} />
        ))}
      </div>
      <ul className="basic-legend" aria-label="Orders by status">
        {rows.map((r) => (
          <li key={r.key}><span className="basic-swatch" style={{ background: r.color }} aria-hidden="true" /><span>{r.label}</span><strong>{r.count}</strong></li>
        ))}
      </ul>
    </div>
  );
}

function BestSellers({ rows }: { rows: ProductSale[] }) {
  const top = rows.slice(0, 3);
  if (!top.length) return <p className="muted">No sales yet in the last 7 days.</p>;
  const max = Math.max(1, ...top.map((r) => Number(r.net_sales)));
  return (
    <ol className="basic-best" aria-label="Best sellers, last 7 days">
      {top.map((r) => (
        <li key={r.product_id}>
          <div className="basic-best-text"><span>{r.product_name}</span><strong>{rupees(r.net_sales)}</strong></div>
          <div className="basic-best-track" aria-hidden="true"><div className="basic-best-fill" style={{ width: `${(100 * Number(r.net_sales)) / max}%` }} /></div>
          <small className="muted">{r.units_sold} sold</small>
        </li>
      ))}
    </ol>
  );
}
