// A buyer picks one size, so "22,24,26" typed in the Size box means three sizes, never one.
export function splitSizes(text: string): string[] {
  const seen = new Set<string>();
  return text.split(/[,;\n]+/).map((s) => s.trim()).filter((s) => {
    const key = s.toLowerCase();
    if (!s || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

// "TSHIRT" + "UK 8.5" -> "TSHIRT-UK-8-5" (SKUs hold only letters, numbers and single dashes).
export function skuForSize(sku: string, size: string): string {
  const suffix = size.toUpperCase().replace(/[^A-Z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  return suffix ? `${sku}-${suffix}` : sku;
}
