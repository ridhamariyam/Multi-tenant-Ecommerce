import { describe, expect, it } from "vitest";
import { categoryLink, EMPTY_SLIDE, linkKind, move, productLink, slidesToSave } from "./slides";

describe("banner slides", () => {
  it("links to the storefront's category and product addresses", () => {
    expect(categoryLink("Kurtis & Sets")).toBe("/collections/kurtis-sets");
    expect(categoryLink("Café Sarees")).toBe("/collections/cafe-sarees");
    expect(productLink("kasavu-saree")).toBe("/products/kasavu-saree");
    expect(linkKind("/collections/sarees")).toBe("category");
    expect(linkKind("/products/x")).toBe("product");
    expect(linkKind("https://wa.me/91")).toBe("custom");
    expect(linkKind(null)).toBe("none");
  });

  it("reorders slides and ignores moves past either end", () => {
    expect(move(["a", "b", "c"], 0, 1)).toEqual(["b", "a", "c"]);
    expect(move(["a", "b", "c"], 2, -1)).toEqual(["a", "c", "b"]);
    expect(move(["a", "b"], 0, -1)).toEqual(["a", "b"]);
    expect(move(["a", "b"], 1, 1)).toEqual(["a", "b"]);
  });

  it("drops slides without a picture and blanks out empty text", () => {
    const saved = slidesToSave([
      { ...EMPTY_SLIDE, image_url: "/media/a.jpg", heading: "  Onam edit ", text: "  " },
      { ...EMPTY_SLIDE, heading: "No picture" },
    ]);
    expect(saved).toEqual([{ ...EMPTY_SLIDE, image_url: "/media/a.jpg", heading: "Onam edit" }]);
  });
});
