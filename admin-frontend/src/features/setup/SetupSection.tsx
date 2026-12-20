import { Link } from "react-router-dom";
import { getSetup } from "../../api/setup";
import type { Setup, SetupItem } from "../../api/setup";
import PageHeader from "../../components/common/PageHeader";
import { useApi } from "../../hooks/useApi";
import { usePlanState } from "../billing/PlanGate";
import StoreProgress from "../lifecycle/StoreProgress";
import "./setup.css";

/** Everything the store needs to take real orders, each with the screen that completes it. */
export default function SetupSection() {
  const setup = useApi(getSetup, []);
  const { billing } = usePlanState();
  return (
    <div className="setup-page">
      <PageHeader title="Setup checklist" subtitle="Everything your store needs to take real orders" />
      {billing && !billing.exempt && <StoreProgress />}
      {setup.error && <div className="status status-error" role="alert">{setup.error}</div>}
      {!setup.data && !setup.error && <div className="state">Loading…</div>}
      {setup.data && <Checklist data={setup.data} />}
    </div>
  );
}

function Checklist({ data }: { data: Setup }) {
  const groups = [...new Set(data.items.map((i) => i.group))];
  return (
    <>
      <section className="panel setup-progress" aria-label="Progress">
        <strong>{data.required_done} of {data.required_total} required steps done</strong>
        <progress max={data.required_total} value={data.required_done} />
        <p className="muted">
          {data.ready_to_sell
            ? "Your store has everything it needs to sell. Publish it and choose a plan if you haven't yet."
            : "Finish the required steps before publishing: until then checkout may refuse orders (for example without GST details or HSN rates)."}
        </p>
      </section>
      {groups.map((group) => (
        <section key={group} className="panel setup-group" aria-labelledby={`setup-${group}`}>
          <h3 id={`setup-${group}`}>{group}</h3>
          <ul>
            {data.items.filter((i) => i.group === group).map((item) => <Row key={item.key} item={item} />)}
          </ul>
        </section>
      ))}
    </>
  );
}

function Row({ item }: { item: SetupItem }) {
  return (
    <li className={`setup-item ${item.done ? "is-done" : ""}`}>
      <span className="setup-mark" aria-hidden="true">{item.done ? "✓" : "○"}</span>
      <div className="setup-text">
        <strong>{item.title}</strong>{" "}
        <span className={`badge ${item.done ? "badge-ok" : item.required ? "badge-warn" : "badge-info"}`}>
          {item.done ? "Done" : item.required ? "Required" : "Recommended"}
        </span>
        <p className="muted">{item.detail}</p>
      </div>
      <Link className="btn" to={item.path} aria-label={`${item.done ? "Review" : "Set up"}: ${item.title}`}>
        {item.done ? "Review" : "Set up"}
      </Link>
    </li>
  );
}
