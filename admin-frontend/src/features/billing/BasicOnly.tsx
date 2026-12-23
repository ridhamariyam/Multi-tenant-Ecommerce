import type { ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { BASIC_HIDDEN, onPath, screenFor } from "../../routes";
import { hasFeature, isBasic, mayChargeGst } from "./basic";
import { usePlanState } from "./PlanGate";
import ProLock, { ExtraOffer } from "./ProLock";

/**
 * A screen the store's plan doesn't include shows why instead: Pro's screens
 * "Available on Pro" with a lock, an extra "not in your plan", and on Basic
 * the few pages Basic leaves out a short notice. The API refuses them too.
 */
export default function BasicUpgradeGuard({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const { billing } = usePlanState();
  const screen = screenFor(pathname);
  if (billing && screen && !hasFeature(billing, screen.feature)) {
    if (screen.extra) {
      return (
        <section className="panel plan-paywall" aria-labelledby="extra-title">
          <h2 id="extra-title">Not in your plan</h2>
          <p>This isn&apos;t part of your plan.</p>
        </section>
      );
    }
    return <ProLock title={screen.title} description={screen.description} feature={screen.feature} />;
  }
  if (mayChargeGst(billing) && onPath(pathname, "/gst")) return <>{children}</>;
  if (!isBasic(billing) || !BASIC_HIDDEN.some((path) => onPath(pathname, path))) return <>{children}</>;
  return (
    <section className="panel plan-paywall" aria-labelledby="basic-upgrade-title">
      <h2 id="basic-upgrade-title">Not included in Basic</h2>
      <p>Your Basic plan covers your store, products, orders, payments and delivery. This page isn&apos;t part of it.</p>
      {onPath(pathname, "/gst") && <ExtraOffer feature="gst_invoices" />}
    </section>
  );
}
