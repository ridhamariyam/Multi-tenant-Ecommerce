import { act, renderHook } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { clearAllSessions } from "../../utils/storage";
import { payOrder } from "./razorpayCheckout";
import { usePlanCheckout } from "./usePlanCheckout";

vi.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ merchant: { email: "o@x.example" } }) }));
vi.mock("./razorpayCheckout", () => ({
  payOrder: vi.fn(async () => ({ kind: "paid", razorpay_order_id: "order_9", razorpay_payment_id: "pay_9", razorpay_signature: "sig" })),
  authorizeSubscription: vi.fn(async () => { throw new Error("no subscription before go-live"); }),
}));

afterEach(() => clearAllSessions());

it("pays a store that isn't open yet with one payment, not a subscription", async () => {
  const mocked = mockFetch(
    route("POST", "/brand/billing/checkout", () => ok({ order_id: "order_9", key_id: "rzp_test_x", amount: 69900, currency: "INR", plan_code: "BASIC", label: "Basic: first month" })),
    route("POST", "/brand/billing/setup-fee/confirm", () => ok({ plans: [] })),
  );
  const paid = vi.fn();
  const { result } = renderHook(() => usePlanCheckout(paid));
  await act(() => result.current.pay("BASIC", "monthly"));
  expect(vi.mocked(payOrder).mock.calls[0][0]).toMatchObject({ orderId: "order_9", amount: 69900 });
  expect(mocked.calls.map((c) => c.url.pathname.replace(/.*\/brand/, ""))).toEqual(["/billing/checkout", "/billing/setup-fee/confirm"]);
  expect(paid).toHaveBeenCalled();
  expect(result.current.action.status?.text).toMatch(/starts the day your store goes live/);
});
