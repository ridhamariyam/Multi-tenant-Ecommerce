import { describe, expect, it } from "vitest";
import { contrast, dominantColours, lightTint, suggestionsFrom } from "./palette";

function pixels(...runs: [number, number, number, number, number][]): number[] {
  // [r, g, b, alpha, count]
  return runs.flatMap(([r, g, b, a, n]) => Array.from({ length: n }, () => [r, g, b, a]).flat());
}

describe("logo colour suggestions", () => {
  it("ranks the logo's colours by use and skips white, black, grey and transparent pixels", () => {
    const data = pixels(
      [255, 255, 255, 255, 500], // white background
      [0, 0, 0, 255, 300], // black outline
      [128, 128, 128, 255, 200], // grey
      [200, 30, 40, 0, 900], // transparent red: ignored
      [122, 35, 49, 255, 120], // maroon
      [190, 150, 60, 255, 60], // gold
    );
    expect(dominantColours(data)).toEqual(["#7a2331", "#be963c"]);
  });

  it("merges near-identical shades into one colour", () => {
    const data = pixels([122, 35, 49, 255, 50], [126, 38, 52, 255, 40], [20, 90, 70, 255, 10]);
    expect(dominantColours(data)).toHaveLength(2);
  });

  it("suggests only colours readable as a button, with a light tint as the background", () => {
    const [maroon, ...rest] = suggestionsFrom(["#7a2331", "#f5e9a0"]);
    expect(rest).toEqual([]); // pale yellow can't carry white text
    expect(maroon.primary).toBe("#7a2331");
    expect(contrast(maroon.secondary, "#222222")).toBeGreaterThan(10);
    expect(lightTint("#000000", 0.5)).toBe("#808080");
  });
});
