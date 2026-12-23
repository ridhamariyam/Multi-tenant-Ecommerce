import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { expect, it, vi } from "vitest";
import { mockFetch, ok, route } from "../../test/fetchMock";
import StoreProgress from "./StoreProgress";

vi.mock("../billing/razorpayCheckout", () => ({ payOrder: vi.fn(async () => ({ kind: "paid", razorpay_order_id: "o1", razorpay_payment_id: "p1", razorpay_signature: "s" })) }));

const PLAN = {
  expected_live: "2027-01-10", late_days: 2, waiting_for_client: true, approved: false, ready_to_build: false,
  steps: [{ label: "We build your store", from: "2027-01-02", to: "2027-01-07", state: "done" }, { label: "You check the preview", from: "2027-01-08", to: "2027-01-08", state: "now" }],
};
const LIFE = {
  stage: "REVIEW", stage_label: "Review", stages: [{ key: "REVIEW", label: "Review" }], setup_deadline: "2027-01-08", deadline_days_left: 1, free_revisions: 1, revisions_used: 0,
  first_payment_done: true, change_requests: [], support_whatsapp: "919999999999", preview_url: null, timeline: PLAN, build_balance: 0,
};
const show = () => render(<MemoryRouter><StoreProgress /></MemoryRouter>);

it("shows the days, the moved live date, and approving the preview", async () => {
  let approved = false;
  mockFetch(
    route("GET", "/brand/lifecycle", () => ok({ ...LIFE, timeline: { ...PLAN, waiting_for_client: !approved, approved } })),
    route("POST", "/brand/approve-preview", () => { approved = true; return ok({ timeline: null }); }),
  );
  show();
  expect(await screen.findByText("10 Jan")).toBeInTheDocument();
  expect(screen.getByText(/Moved by 2 days/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "I like it, make it live" }));
  expect(await screen.findByText(/You approved your store/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "I like it, make it live" })).not.toBeInTheDocument();
});

it("Custom: pays the rest of the build price once", async () => {
  let left = 499900;
  const { calls } = mockFetch(
    route("GET", "/brand/lifecycle", () => ok({ ...LIFE, timeline: null, build_balance: left })),
    route("POST", "/brand/charges/build", () => ok({ order_id: "o1", key_id: "k", amount: left, currency: "INR", label: "Build" })),
    route("POST", "/brand/charges/confirm", () => { left = 0; return ok({ paid: true }); }),
  );
  show();
  await userEvent.click(await screen.findByRole("button", { name: "Pay ₹4,999" }));
  await vi.waitFor(() => expect(screen.queryByRole("button", { name: "Pay ₹4,999" })).not.toBeInTheDocument());
  expect(calls.filter((c) => c.url.pathname.endsWith("/confirm"))).toHaveLength(1);
});
