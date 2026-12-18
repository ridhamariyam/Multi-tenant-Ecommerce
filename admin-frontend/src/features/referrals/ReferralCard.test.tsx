import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import ReferralCard from "./ReferralCard";

const referrals = () => route("GET", "/brand/referrals", () => ok({ code: "shop", link: "https://console.example/register?ref=shop", free_months: 0, referrals: [] }));

describe("Referral card behind the referrals switch", () => {
  it("is hidden and never asks the API while the switch is off", async () => {
    const { calls } = mockFetch(referrals());
    render(<FlagsProvider fixed={ALL_ON}><ReferralCard /></FlagsProvider>);
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.queryByText("Refer a brand, get a month free")).not.toBeInTheDocument();
    expect(calls.some((c) => c.url.pathname === "/api/v1/brand/referrals")).toBe(false);
  });

  it("shows the link when the switch is on", async () => {
    mockFetch(referrals());
    render(<FlagsProvider fixed={{ ...ALL_ON, referrals: true }}><ReferralCard /></FlagsProvider>);
    expect(await screen.findByText("Refer a brand, get a month free")).toBeInTheDocument();
  });
});
