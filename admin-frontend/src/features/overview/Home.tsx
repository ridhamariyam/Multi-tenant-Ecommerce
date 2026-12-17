import { isBasic } from "../billing/basic";
import { usePlanState } from "../billing/PlanGate";
import StoreProgress from "../lifecycle/StoreProgress";
import BasicDashboard from "./BasicDashboard";
import DashboardOverview from "./DashboardOverview";

/** Home: the simple dashboard on Basic, the full one on other plans. */
export default function Home() {
  const { billing, ready } = usePlanState();
  if (!ready) return <p className="state" role="status">Loading…</p>;
  return (
    <>
      {billing && !billing.exempt && <StoreProgress />}
      {isBasic(billing) ? <BasicDashboard /> : <DashboardOverview />}
    </>
  );
}
