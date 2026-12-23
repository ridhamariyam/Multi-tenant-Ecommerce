import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { getBilling } from "../../api/billing";
import type { Billing } from "../../api/billing";
import { dueMessage, isUrgent } from "./paymentDue";
import { useAuth } from "../../auth/AuthContext";
import "./billing.css";

/** Screens a paused brand can still use: paying, and fulfilling orders it already has. */
const OPEN_WHEN_PAUSED = ["/billing", "/orders", "/profile"];

interface PlanState {
  billing: Billing | null;
  /** False while the open brand's billing is first loading (the plan is not known yet). */
  ready: boolean;
  refresh: () => void;
}

export const PlanContext = createContext<PlanState>({ billing: null, ready: true, refresh: () => undefined });
export const usePlanState = () => useContext(PlanContext);

/** Loads the open brand's billing once for the whole console (sidebar, banners, pages). */
export function PlanProvider({ children }: { children: ReactNode }) {
  const { merchant, brandId } = useAuth();
  const { pathname } = useLocation();
  const [loaded, setLoaded] = useState<Billing | null>(null);
  // The brand whose billing has answered (or failed) at least once.
  const [settledFor, setSettledFor] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const enabled = Boolean(merchant && brandId);
  const onBilling = pathname === "/billing";
  const refresh = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    if (!enabled) return;
    let live = true;
    const settle = (data: Billing | null) => {
      if (!live) return;
      setLoaded(data);
      setSettledFor(brandId);
    };
    getBilling()
      .then((r) => settle(r.data ?? null))
      .catch(() => settle(null)); // staff without billing access: no banner
    return () => {
      live = false;
    };
  }, [enabled, brandId, onBilling, version]);

  const billing = enabled ? loaded : null;
  const ready = !enabled || settledFor === brandId;
  return <PlanContext.Provider value={{ billing, ready, refresh }}>{children}</PlanContext.Provider>;
}

/**
 * Merchant mode only: a line on every screen while nothing is paid yet and, when
 * the brand is paused (unpaid too long, or subscription ended), a "choose a plan"
 * screen in place of everything except billing and orders. The server is the
 * authority (the storefront is closed there); this only explains it.
 */
export default function PlanGate({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const { billing } = usePlanState();
  const open = OPEN_WHEN_PAUSED.some((p) => pathname === p || pathname.startsWith(`${p}/`));
  // A payment to make now says more than "being set up" or "not paid yet" (and those are wrong for a live store).
  const due = billing && !billing.paused ? billing.payment_due ?? null : null;
  const inSetup = Boolean(billing?.in_setup) && !due;

  return (
    <>
      {billing && due && (
        <div className={isUrgent(due) ? "plan-banner plan-banner-paused" : "plan-banner"} role={isUrgent(due) ? "alert" : "status"}>
          <span>{dueMessage(billing, due)}</span>
          {pathname !== "/billing" && <Link className="btn primary" to="/billing">{due.kind === "autopay_failed" ? "See details" : due.kind === "soon" ? "Set up payment" : "Pay now"}</Link>}
        </div>
      )}
      {billing?.domain_notices?.map((n) => (
        <div key={n.title} className="plan-banner" role="status">
          <span><strong>{n.title}.</strong> {n.text}</span>
        </div>
      ))}
      {/* Home shows the store's stage in its own line; the banner would say it twice there. */}
      {billing && !billing.paused && inSetup && pathname !== "/" && (
        <div className="plan-banner" role="status">
          <span>
            {billing.first_month_prepaid
              ? "Your store is being set up. Your first month is paid and starts the day it goes live."
              : "Your store is being set up. You'll review it before paying the first month."}
          </span>
        </div>
      )}
      {billing && !billing.paused && !due && billing.not_paid_yet && (
        <div className="plan-banner" role="status">
          <span>Your store is private until you choose a plan and pay. Pay when you&apos;re ready.</span>
          {pathname !== "/billing" && <Link className="btn primary" to="/billing">Choose a plan</Link>}
        </div>
      )}
      {billing && !billing.paused && billing.order_limit && (
        <div className="plan-banner" role="status">
          <span>
            You&apos;ve reached your plan&apos;s {billing.order_limit.limit.toLocaleString("en-IN")} orders this month
            {billing.order_limit.upgrade_plan_name ? `: upgrade to ${billing.order_limit.upgrade_plan_name}` : ""}. Every
            order is still being accepted.
          </span>
          {pathname !== "/billing" && <Link className="btn primary" to="/billing">See plans</Link>}
        </div>
      )}
      {billing && !billing.paused && !billing.order_limit && nearLimit(billing) && (
        <div className="plan-banner" role="status">
          <span>
            You&apos;ve used {nearLimit(billing)!.used.toLocaleString("en-IN")} of {nearLimit(billing)!.limit!.toLocaleString("en-IN")} orders
            this month. Orders past the limit are still accepted.
          </span>
          {pathname !== "/billing" && <Link className="btn" to="/billing">See plans</Link>}
        </div>
      )}
      {billing?.paused && billing.paused_by_team && pathname !== "/billing" && (
        // A missed payment: the dashboard keeps working; only the storefront is closed.
        <div className="plan-banner plan-banner-paused" role="alert">
          <span>Your store is paused until this month&apos;s payment is made: shoppers see a &ldquo;temporarily unavailable&rdquo; page. Everything here still works.</span>
          <Link className="btn primary" to="/billing">How to pay</Link>
        </div>
      )}
      {billing?.paused && !billing.paused_by_team && open && pathname !== "/billing" && (
        <div className="plan-banner plan-banner-paused" role="alert">
          <span>Your store is paused: shoppers can't see it or order.</span>
          <Link className="btn primary" to="/billing">Choose a plan</Link>
        </div>
      )}
      {billing?.paused && !billing.paused_by_team && !open ? <Paywall /> : children}
    </>
  );
}

/** The orders limit once 80% of it is used (null before that, or without a limit). */
function nearLimit(billing: Billing) {
  const orders = billing.limits?.find((l) => l.key === "orders");
  if (!orders?.limit || orders.used * 100 < orders.limit * 80) return null;
  return orders;
}

function Paywall() {
  return (
    <section className="panel plan-paywall" aria-labelledby="paywall-title">
      <h2 id="paywall-title">Choose a plan to reopen your store</h2>
      <p>
        Your plan has ended. Your store is paused, so shoppers can't see it or place orders. Nothing has been deleted: your
        products, orders and settings are all here and come back the moment you pay.
      </p>
      <p className="muted">You can still open Orders to fulfil orders you already have.</p>
      <div className="plan-paywall-actions">
        <Link className="btn primary" to="/billing">See plans</Link>
        <Link className="btn" to="/orders">Orders</Link>
      </div>
    </section>
  );
}
