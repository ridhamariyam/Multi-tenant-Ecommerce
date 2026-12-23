import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { isExistingAdminRoute, SUPERADMIN_PAGES } from "./serverRoutes";

// Every <Route path="..."> in App.tsx, as a sample URL (":param" -> "x").
const appRoutes = [...readFileSync(resolve(__dirname, "../../App.tsx"), "utf8").matchAll(/path="([^"]+)"/g)]
  .map((m) => m[1])
  .filter((p) => p !== "*")
  .map((p) => p.replace(/\/\*$/, "")) // "partner/*": the portal's home; its pages are checked below
  .map((p) => p.replace(/^\//, "").split("/").map((s) => (s.startsWith(":") ? "x" : s)));

describe("server-rendered console routes", () => {
  it("serves every client route on a direct load", () => {
    expect(appRoutes.length).toBeGreaterThan(30);
    const missing = appRoutes.filter((segs) => !isExistingAdminRoute(segs)).map((s) => s.join("/"));
    expect(missing).toEqual([]);
  });

  it("serves the partner portal's pages", () => {
    const portal = readFileSync(resolve(__dirname, "../../features/partner/PartnerPortal.tsx"), "utf8");
    const pages = [...portal.matchAll(/<Route path="([a-z-]+)"/g)].map((m) => m[1]);
    expect(pages.length).toBeGreaterThan(8);
    for (const page of pages) expect(isExistingAdminRoute(["partner", page])).toBe(true);
    expect(isExistingAdminRoute(["partner", "nope"])).toBe(false);
  });

  it("serves every Super admin page", () => {
    const console_ = readFileSync(resolve(__dirname, "../../features/platform/PlatformConsole.tsx"), "utf8");
    const pages = [...console_.matchAll(/<Route path="\/([a-z-]+)"/g)].map((m) => m[1]);
    expect(pages.length).toBeGreaterThan(8);
    expect(pages.filter((p) => !SUPERADMIN_PAGES.has(p))).toEqual([]);
  });

  it("still 404s unknown paths", () => {
    expect(isExistingAdminRoute(["nope"])).toBe(false);
    expect(isExistingAdminRoute(["orders", "x", "y"])).toBe(false);
    expect(isExistingAdminRoute(["billing", "x"])).toBe(false);
  });
});
