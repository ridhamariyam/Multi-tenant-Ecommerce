import { isBasic } from "../billing/basic";
import { usePlanState } from "../billing/PlanGate";
import { StoreStatusLine } from "../lifecycle/StoreProgress";
import BasicDashboard from "./BasicDashboard";
import DashboardOverview from "./DashboardOverview";

/** Home: the simple dashboard on Basic, the full one on other plans. */
export default function Home() {
  const { billing, ready } = usePlanState();
  if (!ready) return <p className="state" role="status">Loading…</p>;
  return (
    <>
      {/* The full progress card is under Settings › Setup checklist; Home keeps one line. */}
      {billing && !billing.exempt && <StoreStatusLine />}
      {isBasic(billing) ? <BasicDashboard /> : <DashboardOverview />}
    </>
  );
}
