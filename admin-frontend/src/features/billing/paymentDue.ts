import type { Billing, PaymentDue } from "../../api/billing";

const rupees = (paise: number) => `₹${(paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const day = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });

/** Something went wrong or is late, rather than simply coming up. */
export const isUrgent = (due: PaymentDue) => due.kind !== "first" && due.kind !== "soon";

/** The dashboard's line when a payment is due, in simple words. */
export function dueMessage(billing: Billing, due: PaymentDue): string {
  const amount = billing.next_payment ? ` of ${rupees(billing.next_payment.total)}` : "";
  const pauses = due.pauses_at ? day(due.pauses_at) : null;
  const on = due.due_at ? day(due.due_at) : null;
  if (due.kind === "first") return `Your first payment${amount} is due.${due.never_pauses ? "" : " Pay now to keep your store running."}`;
  if (due.kind === "soon") return `Your payment${amount} is due on ${on}. Set up automatic payment now; nothing is charged before that day.`;
  if (due.kind === "autopay_failed") {
    return `Your automatic payment didn't go through. Please check that your UPI or card has enough money.${
      pauses && !due.never_pauses ? ` If it isn't paid by ${pauses}, your store will be paused.` : ""
    }`;
  }
  if (due.kind === "autopay_stopped") {
    const now = billing.next_payment ? `${rupees(billing.next_payment.total)} now` : "now";
    return `Your automatic payment didn't go through. Please pay ${now}.`;
  }
  if (due.never_pauses) return `Your payment${amount} was due on ${on}.`;
  return `Your payment${amount} was due on ${on}.${
    pauses ? ` Pay by ${pauses} to keep your store open.` : " Please pay now to keep your store running."
  }`;
}
