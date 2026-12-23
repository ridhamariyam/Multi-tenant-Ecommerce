import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Client } from "../../api/clients";
import { ALL_ON, FlagsProvider } from "../../flags/FlagsContext";
import { mockFetch, ok, route } from "../../test/fetchMock";
import { clearAllSessions, savePlatformTokens } from "../../utils/storage";
import { DomainsSection, PrivateTemplateSection } from "./ClientStoreTools";

const P = "/platform/admin/brands/b1/private-template";
const TEMPLATES = [{ key: "classic", name: "Default" }, { key: "sol", name: "Sol" }];
const client = (domains: unknown[]) => ({ name: "Asha", domains }) as unknown as Client;
const D = { id: "d1", domain: "asha.in", verified: true, expires_at: "2027-03-01T00:00:00Z", source: "rdap" };

afterEach(() => clearAllSessions());

describe("a new template for a live store", () => {
  it("is built behind a private link, and goes live only after a second click", async () => {
    savePlatformTokens("a", "r");
    let building: string | null = null;
    const { calls } = mockFetch(
      route("GET", "/platform/admin/templates", () => ok(TEMPLATES)),
      route("GET", P, () => ok({ template: building, preview_url: building ? "https://asha.example/?preview=t" : null })),
      route("PUT", P, (_, init) => { building = JSON.parse(String(init.body)).template; return ok({ template: building, preview_url: null }); }),
      route("POST", `${P}/switch`, () => { building = null; return ok({ template: null, preview_url: null }); }),
    );
    const onSaved = vi.fn();
    render(<PrivateTemplateSection brandId="b1" name="Asha" onSaved={onSaved} />);
    await screen.findByRole("option", { name: "Sol" });
    await userEvent.selectOptions(screen.getByLabelText("Template"), "sol");
    await userEvent.click(screen.getByRole("button", { name: "Build privately" }));
    expect(await screen.findByRole("link", { name: "Open the private link" })).toHaveAttribute("href", "https://asha.example/?preview=t");
    const switched = () => calls.some((c) => c.url.pathname.endsWith("/switch"));
    await userEvent.click(screen.getByRole("button", { name: "Switch to it" }));
    expect(switched()).toBe(false);
    await userEvent.click(await screen.findByRole("button", { name: "Switch now" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    expect(switched()).toBe(true);
  });
});

describe("when a client's domain runs out", () => {
  const show = (on: boolean, domains: unknown[], onSaved = vi.fn()) => {
    render(<FlagsProvider fixed={{ ...ALL_ON, domain_reminders: on }}><DomainsSection client={client(domains)} onSaved={onSaved} /></FlagsProvider>);
    return onSaved;
  };

  it("can be looked up again", async () => {
    savePlatformTokens("a", "r");
    mockFetch(route("POST", "/platform/admin/domains/d1/expiry/look-up", () => ok(D)));
    const onSaved = show(true, [D]);
    expect(screen.getByLabelText("Runs out on")).toHaveValue("2027-03-01");
    await userEvent.click(screen.getByRole("button", { name: "Look it up" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
  });

  it("is hidden while reminders are off, or with no domain", () => {
    show(false, [D]);
    show(true, []);
    expect(screen.queryByText("Own domain")).not.toBeInTheDocument();
  });
});
