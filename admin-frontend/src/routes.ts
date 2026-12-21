import type { PlatformFlag } from "./api/flags";
import { P } from "./auth/permissions";

export interface NavItem {
  path: string;
  label: string;
  permission?: string;
  adminOnly?: boolean;
  /** Only with a merchant account and a brand open. */
  brandOnly?: boolean;
  /** Hidden while this platform feature flag is off (parked features). */
  flag?: PlatformFlag;
  /** A plan feature the screen needs: Pro screens show locked without it, extras are hidden. */
  feature?: string;
}

// Sidebar structure. Each screen's route in App.tsx uses the same permission.
export const NAV_GROUPS: { title: string; items: NavItem[] }[] = [
  {
    title: "Overview",
    items: [
      { path: "/", label: "Dashboard", permission: P.dashboard },
      { path: "/reports", label: "Reports & analytics", permission: P.reports },
    ],
  },
  {
    title: "Sales",
    items: [
      { path: "/orders", label: "Orders", permission: P.ordersView },
      { path: "/whatsapp-orders", label: "WhatsApp orders", permission: P.ordersView, feature: "whatsapp_order_requests", flag: "whatsapp_orders" },
      { path: "/customers", label: "Customers", permission: P.customersView, feature: "customer_accounts" },
      { path: "/campaigns", label: "Email campaigns", permission: P.customersView, feature: "email_campaigns" },
      { path: "/payments", label: "Payments", permission: P.paymentsView },
      { path: "/cod", label: "Cash on delivery", permission: P.paymentsView },
      { path: "/online-payments", label: "Online payments", permission: P.settingsView },
      { path: "/coupons", label: "Coupons", permission: P.couponsView, feature: "coupons" },
    ],
  },
  {
    title: "Grow",
    items: [
      { path: "/abandoned-carts", label: "Abandoned carts", permission: P.ordersView, feature: "abandoned_cart_list" },
      { path: "/ads-tracking", label: "Ads tracking", adminOnly: true, brandOnly: true, feature: "ads_tracking" },
      { path: "/product-feed", label: "Instagram & Google", adminOnly: true, brandOnly: true, feature: "product_feed" },
      { path: "/domain", label: "Own domain", adminOnly: true, brandOnly: true, feature: "custom_domains" },
    ],
  },
  {
    title: "Catalogue",
    items: [
      { path: "/products", label: "Products", permission: P.catalogueView },
      { path: "/categories", label: "Categories", permission: P.catalogueView },
      { path: "/inventory", label: "Inventory", permission: P.catalogueView },
      { path: "/reviews", label: "Reviews", permission: P.reviewsView },
      { path: "/ai-studio", label: "AI studio", permission: P.catalogueView, brandOnly: true, flag: "ai_studio" },
      { path: "/lookbooks", label: "Lookbooks", permission: P.catalogueView, feature: "lookbooks" },
    ],
  },
  {
    title: "Content",
    items: [{ path: "/cms", label: "Website content", permission: P.cmsView }],
  },
  {
    title: "Store",
    items: [
      { path: "/setup", label: "Setup checklist", adminOnly: true, brandOnly: true },
      { path: "/design", label: "Store design", adminOnly: true, brandOnly: true },
      { path: "/customise", label: "Customise store", adminOnly: true, brandOnly: true },
      { path: "/store", label: "Store & branding", adminOnly: true, brandOnly: true },
      { path: "/team", label: "Team", adminOnly: true, brandOnly: true, feature: "team_roles" },
      { path: "/billing", label: "Plan & billing", adminOnly: true, brandOnly: true },
    ],
  },
  {
    title: "Settings",
    items: [
      { path: "/delivery", label: "Delivery", permission: P.settingsView },
      { path: "/gst", label: "GST & invoicing", permission: P.settingsView },
      { path: "/return-reasons", label: "Return reasons", permission: P.ordersView },
      { path: "/integrations", label: "Integrations", permission: P.settingsView },
      { path: "/staff", label: "Staff & permissions", adminOnly: true, feature: "team_roles" },
      { path: "/activity", label: "Activity log", permission: P.audit },
    ],
  },
];

export interface BasicTab {
  path: string;
  label: string;
  permission?: string;
  adminOnly?: boolean;
  brandOnly?: boolean;
  /** Shown only when the store has this feature (extras switched on per store). */
  feature?: string;
}

/** One entry of the Basic menu; `tabs` are sibling pages shown as a strip on each of them. */
export interface BasicEntry extends NavItem {
  tabs?: BasicTab[];
}

// The Basic console: one flat list of what Basic includes (spec 2026-12-12-basic-console).
// Each entry and tab keeps the permission of the matching NAV_GROUPS item.
export const BASIC_NAV: BasicEntry[] = [
  { path: "/", label: "Home", permission: P.dashboard },
  {
    path: "/orders", label: "Orders", permission: P.ordersView,
    tabs: [
      { path: "/orders", label: "Orders", permission: P.ordersView },
      { path: "/whatsapp-orders", label: "WhatsApp orders", permission: P.ordersView, feature: "whatsapp_order_requests" },
      { path: "/reports", label: "Sales report", permission: P.reports },
    ],
  },
  {
    path: "/products", label: "Products", permission: P.catalogueView,
    tabs: [
      { path: "/products", label: "Products", permission: P.catalogueView },
      { path: "/categories", label: "Categories", permission: P.catalogueView },
      { path: "/inventory", label: "Stock", permission: P.catalogueView },
    ],
  },
  { path: "/reviews", label: "Reviews", permission: P.reviewsView },
  {
    path: "/design", label: "My store", adminOnly: true, brandOnly: true,
    tabs: [
      { path: "/design", label: "Store design", adminOnly: true, brandOnly: true },
      { path: "/customise", label: "Look & banners", adminOnly: true, brandOnly: true },
      { path: "/store", label: "Store details", adminOnly: true, brandOnly: true },
      { path: "/cms", label: "Website pages", permission: P.cmsView },
    ],
  },
  {
    path: "/payments", label: "Payments", permission: P.paymentsView,
    tabs: [
      { path: "/payments", label: "Received", permission: P.paymentsView },
      { path: "/cod", label: "Cash on delivery", permission: P.paymentsView },
      { path: "/online-payments", label: "Online payments", permission: P.settingsView },
    ],
  },
  { path: "/delivery", label: "Delivery", permission: P.settingsView },
  { path: "/billing", label: "Plan & billing", adminOnly: true, brandOnly: true },
  // Settings and Profile in plain sight (2026-12-20); the setup checklist lives under Settings, not as its own entry.
  {
    path: "/settings", label: "Settings",
    tabs: [
      { path: "/settings", label: "Settings" },
      { path: "/setup", label: "Setup checklist", adminOnly: true, brandOnly: true },
    ],
  },
  { path: "/profile", label: "Profile" },
];

/** Pro's screens, listed on Basic with a lock: they open "Available on Pro". */
export const BASIC_LOCKED: NavItem[] = [
  { path: "/abandoned-carts", label: "Abandoned carts", permission: P.ordersView, feature: "abandoned_cart_list" },
  { path: "/ads-tracking", label: "Ads tracking", adminOnly: true, brandOnly: true, feature: "ads_tracking" },
  { path: "/product-feed", label: "Instagram & Google", adminOnly: true, brandOnly: true, feature: "product_feed" },
  { path: "/coupons", label: "Coupons", permission: P.couponsView, feature: "coupons" },
  { path: "/customers", label: "Customer accounts", permission: P.customersView, feature: "customer_accounts" },
  { path: "/team", label: "Staff logins", adminOnly: true, brandOnly: true, feature: "team_roles" },
  { path: "/domain", label: "Own domain", adminOnly: true, brandOnly: true, feature: "custom_domains" },
];

export interface LockedScreen {
  paths: string[];
  feature: string;
  title: string;
  description: string;
  /** An extra (Custom clients only): "not in your plan" rather than "Available on Pro". */
  extra?: boolean;
}

/** Screens that need a plan feature. Without it they show a lock instead (the API refuses them too). */
export const FEATURE_SCREENS: LockedScreen[] = [
  { paths: ["/ads-tracking"], feature: "ads_tracking", title: "Ads tracking", description: "Add your Meta Pixel and Google Analytics IDs so your Instagram, Facebook and Google ads can see who visits and buys." },
  { paths: ["/abandoned-carts"], feature: "abandoned_cart_list", title: "Abandoned carts", description: "See shoppers who left items in their cart, and message them on WhatsApp with one tap." },
  { paths: ["/product-feed"], feature: "product_feed", title: "Instagram & Google product feed", description: "A product feed for Meta Commerce Manager and Google Merchant Center, on your own domain." },
  { paths: ["/coupons", "/discounts"], feature: "coupons", title: "Coupons and discount codes", description: "Percentage or flat discounts with expiry dates, usage limits and minimum orders, applied at checkout." },
  { paths: ["/customers"], feature: "customer_accounts", title: "Customer accounts", description: "Shoppers sign in with Google or email and see their order history. Guest checkout keeps working." },
  { paths: ["/team", "/staff", "/users", "/roles"], feature: "team_roles", title: "Staff logins", description: "Give your team their own logins with the right permissions." },
  { paths: ["/domain"], feature: "custom_domains", title: "Your own domain", description: "Use your own web address (like yourshop.in). We set it up for you, and the \"Powered by\" line goes away." },
  { paths: ["/lookbooks"], feature: "lookbooks", title: "Lookbooks", description: "Shoppable looks for your home page.", extra: true },
  { paths: ["/campaigns"], feature: "email_campaigns", title: "Email campaigns", description: "Emails to your customers.", extra: true },
  { paths: ["/whatsapp-orders"], feature: "whatsapp_order_requests", title: "WhatsApp orders", description: "Orders sent on WhatsApp, confirmed once paid.", extra: true },
];

export const screenFor = (pathname: string) => FEATURE_SCREENS.find((s) => s.paths.some((p) => onPath(pathname, p)));

// Pages Basic does not include: hidden from its menu, and an upgrade notice if opened directly.
export const BASIC_HIDDEN = [
  "/analytics", "/ai-studio", "/activity", "/audit-logs", "/return-reasons", "/integrations",
  "/gst", // no GST on Basic (2026-12-19): a Basic store is never GST registered
];

/** Whether `pathname` is `path` or a page under it ("/" matches only itself). */
export const onPath = (pathname: string, path: string) =>
  path === "/" ? pathname === "/" : pathname === path || pathname.startsWith(`${path}/`);
