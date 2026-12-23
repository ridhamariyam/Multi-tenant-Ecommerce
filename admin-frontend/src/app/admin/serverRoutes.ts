/**
 * Console URLs the Next.js server renders (anything else gets a real 404).
 * The client router in App.tsx owns the screens; this list must cover every
 * one of its paths so a direct load or refresh works. `serverRoutes.test.ts`
 * fails when App.tsx gains a route that is missing here.
 */
export const SINGLE_SEGMENT_ROUTES = new Set([
  // public / account
  "signin", "login", "register", "start", "forgot-password", "reset-password", "brands", "sales", "platform" /* redirects to /superadmin */,
  // workspace
  "profile", "settings", "notifications", "dashboard", "setup", "reports", "analytics",
  "orders", "whatsapp-orders", "customers", "campaigns", "payments", "cod", "coupons", "discounts",
  "products", "categories", "inventory", "reviews", "ai-studio",
  "cms", "banners", "content", "delivery", "gst", "return-reasons", "integrations", "online-payments",
  "store", "customise", "design", "domains", "team", "billing", "staff", "users", "roles", "activity", "audit-logs",
  // Pro tools
  "abandoned-carts", "product-feed", "domain", "whatsapp", "assistant",
  // Referral Partner portal home (its pages below)
  "partner",
]);

/** /partner/<page>: the partner portal's own screens (PartnerPortal.tsx, PartnerAuth.tsx). */
export const PARTNER_PAGES = new Set([
  "register", "login", "terms", "setup", "links", "customers", "network", "commissions", "rewards", "payouts", "marketing", "profile", "help", "new-client",
]);

/** /superadmin/<page>: the operator console's own screens (PlatformConsole.tsx). */
export const SUPERADMIN_PAGES = new Set([
  "login", "clients", "client-links", "emails", "inbox", "sales", "plans", "domains", "applications", "partners", "accounts", "system",
]);

// "join/<token>": the private link a client is sent; always opened directly.
const DETAIL_PARENTS = new Set(["orders", "whatsapp-orders", "customers", "products", "join"]);

export function isExistingAdminRoute(segments: string[]): boolean {
  if (segments.length === 0) return true;
  if (segments.length === 1) return SINGLE_SEGMENT_ROUTES.has(segments[0]);
  if (segments.length === 2 && segments[0] === "partner") return PARTNER_PAGES.has(segments[1]);
  if (segments.length === 2) return DETAIL_PARENTS.has(segments[0]) && Boolean(segments[1]);
  if (segments.length === 3) return segments[0] === "products" && segments[2] === "edit" && Boolean(segments[1]);
  return false;
}
