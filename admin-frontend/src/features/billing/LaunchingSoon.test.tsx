import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { FlagsProvider } from "../../flags/FlagsContext";
import type { PlatformFlags } from "../../api/flags";
import type { Billing } from "../../api/billing";
import LaunchingSoon, { SOON_LINE, SoonPage } from "./LaunchingSoon";
import { PlanContext } from "./PlanGate";

const OFF: PlatformFlags = { shiprocket: false, ai_studio: false, whatsapp_api_soon: true, assistant_soon: true };
const plan = (code: string, features: Record<string, boolean>) => ({ plan: { code, features }, effective_plan: { code, features } }) as unknown as Billing;
const PRO = plan("PRO", { team_roles: true, customer_accounts: true });
const BASIC = plan("BASIC", {});

const open = (flags: PlatformFlags, billing: Billing) => render(
  <MemoryRouter initialEntries={["/whatsapp"]}>
    <FlagsProvider fixed={flags}><PlanContext.Provider value={{ billing, ready: true, refresh: () => undefined }}>
      <Routes>
        <Route path="/whatsapp" element={<SoonPage flag="whatsapp_api"><p>The real screen</p></SoonPage>} />
        <Route path="/" element={<p>Home</p>} />
      </Routes>
    </PlanContext.Provider></FlagsProvider>
  </MemoryRouter>,
);

describe("Launching soon", () => {
  it("names both, and drops each one on its own", () => {
    const { rerender } = render(<FlagsProvider fixed={OFF}><LaunchingSoon /></FlagsProvider>);
    expect(screen.getByText("WhatsApp messages")).toBeTruthy();
    expect(screen.getByText("Quick answers")).toBeTruthy();
    expect(screen.getByText(SOON_LINE)).toBeTruthy();
    rerender(<FlagsProvider key="2" fixed={{ ...OFF, whatsapp_api_soon: false }}><LaunchingSoon /></FlagsProvider>);
    expect(screen.queryByText("WhatsApp messages")).toBeNull();
    expect(screen.getByText("Quick answers")).toBeTruthy();
  });

  it("shows Pro a notice with nothing to pay", () => {
    open(OFF, PRO);
    expect(screen.getByText(/nothing to set up or pay now/)).toBeTruthy();
    expect(screen.queryByRole("button")).toBeNull();
  });

  it("sends Basic home, even with a direct link", () => {
    open(OFF, BASIC);
    expect(screen.getByText("Home")).toBeTruthy();
  });

  it("opens the real screen once it is on", () => {
    open({ ...OFF, whatsapp_api: true, whatsapp_api_soon: false }, PRO);
    expect(screen.getByText("The real screen")).toBeTruthy();
  });
});
