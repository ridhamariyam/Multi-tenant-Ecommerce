import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { TwoStepCard } from "./TwoStep";

describe("two-step login card", () => {
  it("turns it on with the app key and a first code", async () => {
    const { calls } = mockFetch(
      route("GET", "/platform/auth/two-step", () => ok({ enabled: false, enabled_at: null })),
      route("POST", "/platform/auth/two-step/setup", () => ok({ secret: "ABCDEFGHIJKLMNOP", otpauth_uri: "otpauth://totp/Ecommee:ops?secret=ABCDEFGHIJKLMNOP" })),
      route("POST", "/platform/auth/two-step/enable", () => ok({ enabled: true, enabled_at: "2026-12-19T08:00:00Z" })),
    );
    render(<TwoStepCard />);
    await userEvent.click(await screen.findByRole("button", { name: "Turn on two-step login" }));
    expect(await screen.findByLabelText("Setup key")).toHaveTextContent("ABCD EFGH IJKL MNOP");
    expect(screen.getByRole("link", { name: "Open in authenticator app" })).toHaveAttribute("href", expect.stringMatching(/^otpauth:\/\/totp\//));
    const confirm = screen.getByRole("button", { name: "Confirm and turn on" });
    expect(confirm).toBeDisabled();
    await userEvent.type(screen.getByLabelText("6-digit code from your authenticator app"), "654321");
    await userEvent.click(confirm);
    expect(await screen.findByText(/Two-step login is on/)).toBeInTheDocument();
    const enabled = calls.find((c) => c.url.pathname.endsWith("/two-step/enable"))!;
    expect(JSON.parse(String(enabled.init.body))).toEqual({ code: "654321" });
  });

  it("says it is off for everyone when the login code is switched off", async () => {
    mockFetch(route("GET", "/platform/auth/two-step", () => ok({ enabled: true, enabled_at: null, required: false, available: false })));
    render(<TwoStepCard />);
    expect(await screen.findByText(/Off for every super admin/)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("turns it off only with the password and a code", async () => {
    const { calls } = mockFetch(
      route("GET", "/platform/auth/two-step", () => ok({ enabled: true, enabled_at: "2026-12-19T08:00:00Z" })),
      route("POST", "/platform/auth/two-step/disable", () => ok({ enabled: false, enabled_at: null })),
    );
    render(<TwoStepCard />);
    const off = await screen.findByRole("button", { name: "Turn off two-step login" });
    expect(off).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Password (to turn it off)"), "secret-pass");
    await userEvent.type(screen.getByLabelText("6-digit code from your authenticator app"), "111222");
    await userEvent.click(off);
    expect(await screen.findByText("Two-step login is off.")).toBeInTheDocument();
    const sent = calls.find((c) => c.url.pathname.endsWith("/two-step/disable"))!;
    expect(JSON.parse(String(sent.init.body))).toEqual({ password: "secret-pass", code: "111222" });
  });
});
