import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { isExistingAdminRoute } from "./serverRoutes";

// Every <Route path="..."> in App.tsx, as a sample URL (":param" -> "x").
const appRoutes = [...readFileSync(resolve(__dirname, "../../App.tsx"), "utf8").matchAll(/path="([^"]+)"/g)]
  .map((m) => m[1])
  .filter((p) => p !== "*")
  .map((p) => p.replace(/^\//, "").split("/").map((s) => (s.startsWith(":") ? "x" : s)));

describe("server-rendered console routes", () => {
  it("serves every client route on a direct load", () => {
    expect(appRoutes.length).toBeGreaterThan(30);
    const missing = appRoutes.filter((segs) => !isExistingAdminRoute(segs)).map((s) => s.join("/"));
    expect(missing).toEqual([]);
  });

  it("still 404s unknown paths", () => {
    expect(isExistingAdminRoute(["nope"])).toBe(false);
    expect(isExistingAdminRoute(["orders", "x", "y"])).toBe(false);
    expect(isExistingAdminRoute(["billing", "x"])).toBe(false);
  });
});
