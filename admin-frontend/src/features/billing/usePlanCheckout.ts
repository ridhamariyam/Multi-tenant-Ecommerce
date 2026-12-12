import { confirmCheckout, startCheckout } from "../../api/billing";
import type { Billing } from "../../api/billing";
import { useAuth } from "../../auth/AuthContext";
import { useAction } from "../../hooks/useAction";
import { authorizeSubscription } from "./razorpayCheckout";

const date = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { dateStyle: "medium" });

/**
 * Pay for a plan through Razorpay Subscriptions; `onPaid` gets the updated billing.
 * Pass the page's own `useAction()` to show progress and errors in its status line.
 */
export function usePlanCheckout(onPaid: (next: Billing) => void, shared?: ReturnType<typeof useAction>) {
  const { merchant } = useAuth();
  const own = useAction();
  const action = shared ?? own;

  async function pay(planCode: string, billingPeriod?: "monthly" | "yearly") {
    const started = await action.run(() => startCheckout(planCode, billingPeriod), null, "Could not start the payment");
    if (!started?.data) return;
    const c = started.data;
    let result;
    try {
      result = await authorizeSubscription(
        {
          keyId: c.key_id,
          subscriptionId: c.subscription_id,
          description: c.first_charge_at
            ? `${c.plan_name} — first charge ${date(c.first_charge_at)}, then monthly`
            : `${c.plan_name} — monthly`,
          email: merchant?.email,
        },
        (message) => action.setStatus({ type: "error", text: message }),
      );
    } catch (e) {
      action.setStatus({ type: "error", text: e instanceof Error ? e.message : String(e) });
      return;
    }
    if (result.kind === "dismissed") {
      action.setStatus({ type: "error", text: "Payment window closed. Your plan has not changed." });
      return;
    }
    const { kind: _kind, ...signed } = result;
    void _kind;
    const confirmed = await action.run(() => confirmCheckout(signed), `You're on ${c.plan_name}.`, "Could not confirm the payment");
    if (confirmed?.data) onPaid(confirmed.data);
  }

  return { action, pay };
}
