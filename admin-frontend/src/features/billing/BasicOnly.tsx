import type { ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { BASIC_HIDDEN, onPath } from "../../routes";
import { isBasic } from "./basic";
import { usePlanState } from "./PlanGate";

/** On Basic, a page Basic doesn't include shows a short notice instead (only Basic is on sale for now). */
export default function BasicUpgradeGuard({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const { billing } = usePlanState();
  if (!isBasic(billing) || !BASIC_HIDDEN.some((path) => onPath(pathname, path))) return <>{children}</>;
  return (
    <section className="panel plan-paywall" aria-labelledby="basic-upgrade-title">
      <h2 id="basic-upgrade-title">Not included in Basic</h2>
      <p>Your Basic plan covers your store, products, orders, payments and delivery. This page isn&apos;t part of it.</p>
    </section>
  );
}
