import { confirmCheckout, confirmSetupFee, startCheckout } from "../../api/billing";
import type { Billing } from "../../api/billing";
import { useAuth } from "../../auth/AuthContext";
import { useAction } from "../../hooks/useAction";
import { authorizeSubscription, payOrder } from "./razorpayCheckout";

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
    const onFailed = (message: string) => action.setStatus({ type: "error", text: message });
    if ("order_id" in c) {
      const paid = await action.run(
        () => payOrder({ keyId: c.key_id, orderId: c.order_id, amount: c.amount, description: c.label, email: merchant?.email }, onFailed),
        null, "Could not open the payment",
      );
      if (!paid) return;
      if (paid.kind === "dismissed") {
        action.setStatus({ type: "error", text: "Payment window closed. Nothing was paid." });
        return;
      }
      const { razorpay_order_id, razorpay_payment_id, razorpay_signature } = paid;
      const done = await action.run(
        () => confirmSetupFee({ razorpay_order_id, razorpay_payment_id, razorpay_signature }),
        "Payment received. Your paid time starts the day your store goes live.", "Could not confirm the payment",
      );
      if (done?.data) onPaid(done.data);
      return;
    }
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
        onFailed,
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
