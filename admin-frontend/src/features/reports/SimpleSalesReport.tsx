import { useState } from "react";
import { downloadReport, getReport } from "../../api/reports";
import StatusMessage from "../../components/common/StatusMessage";
import { useAction } from "../../hooks/useAction";
import { useApi } from "../../hooks/useApi";
import { formatMoney } from "../../utils/formatters";
import { BarChart, TrendChart } from "./ReportCharts";
import type { ReportRow as Row } from "./ReportTable";
import "./reports.css";

type Range = { start_date: string; end_date: string };
const DAY = 86400000;
const iso = (date: Date) => date.toISOString().slice(0, 10);

const PERIODS = [
  { key: "today", label: "Today", days: 0 },
  { key: "week", label: "7 days", days: 6 },
  { key: "month", label: "30 days", days: 29 },
  { key: "this-month", label: "This month", days: -1 },
] as const;
type Period = (typeof PERIODS)[number]["key"];

function rangeFor(period: Period): Range {
  const now = new Date(`${iso(new Date())}T00:00:00Z`);
  const end_date = iso(now);
  if (period === "this-month") return { start_date: `${end_date.slice(0, 7)}-01`, end_date };
  const days = PERIODS.find((p) => p.key === period)!.days;
  return { start_date: iso(new Date(now.getTime() - days * DAY)), end_date };
}

/** Basic's sales report: pick a period, see three numbers, one chart and the top products; download it. */
export default function SimpleSalesReport() {
  const [period, setPeriod] = useState<Period>("month");
  const range = rangeFor(period);
  const sales = useApi(() => getReport<{ rows: Row[]; summary: Row; currency?: string }>("sales", { ...range, group_by: "day" }), [range.start_date, range.end_date]);
  const products = useApi(() => getReport<Row[]>("sales-by-product", range), [range.start_date, range.end_date]);
  const download = useAction();
  const d = sales.data;
  const money = (value: Row[string] | undefined) => (value == null ? "—" : formatMoney(value, d?.currency));
  return (
    <div className="simple-report">
      <div className="simple-report-head">
        <h2>Sales</h2>
        <button type="button" className="btn" disabled={download.busy} onClick={() => download.run(() => downloadReport("sales", { ...range, group_by: "day" }, "xlsx"), null, "Download failed")}>
          {download.busy ? "Preparing…" : "Download Excel"}
        </button>
      </div>
      <StatusMessage status={download.status} />
      <div className="simple-report-periods" role="group" aria-label="Period">
        {PERIODS.map((p) => <button key={p.key} type="button" aria-pressed={period === p.key} onClick={() => setPeriod(p.key)}>{p.label}</button>)}
      </div>
      {sales.error && <p role="alert" className="status status-error">{sales.error}</p>}
      <ul className="simple-report-numbers" aria-label="Sales at a glance">
        <li><span>Sales</span><strong>{sales.loading ? "…" : money(d?.summary.net_revenue)}</strong></li>
        <li><span>Orders</span><strong>{sales.loading ? "…" : String(d?.summary.orders ?? 0)}</strong></li>
        <li><span>Average order</span><strong>{sales.loading ? "…" : money(d?.summary.average_order_value)}</strong></li>
      </ul>
      <section className="panel simple-report-panel">
        {d ? <TrendChart title="Sales by day" rows={d.rows} field="revenue" currency /> : <p className="muted">Loading…</p>}
      </section>
      <section className="panel simple-report-panel">
        {products.data
          ? products.data.length ? <BarChart title="Top products" rows={products.data.slice(0, 5)} labelKey="product_name" valueKey="net_sales" currency /> : <p className="muted">No products sold in this period.</p>
          : <p className="muted">{products.error ? "Top products couldn't load." : "Loading…"}</p>}
      </section>
    </div>
  );
}
