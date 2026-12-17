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
      { path: "/customers", label: "Customers", permission: P.customersView },
      { path: "/campaigns", label: "Email campaigns", permission: P.customersView },
      { path: "/payments", label: "Payments", permission: P.paymentsView },
      { path: "/cod", label: "Cash on delivery", permission: P.paymentsView },
      { path: "/coupons", label: "Coupons", permission: P.couponsView },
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
      { path: "/lookbooks", label: "Lookbooks", permission: P.catalogueView },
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
      { path: "/customise", label: "Customise store", adminOnly: true, brandOnly: true },
      { path: "/store", label: "Store & branding", adminOnly: true, brandOnly: true },
      { path: "/team", label: "Team", adminOnly: true, brandOnly: true },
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
      { path: "/staff", label: "Staff & permissions", adminOnly: true },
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
}

/** One entry of the Basic menu; `tabs` are sibling pages shown as a strip on each of them. */
export interface BasicEntry extends NavItem {
  tabs?: BasicTab[];
}

// The Basic console: one flat list of what Basic includes (spec 2026-12-12-basic-console).
// Each entry and tab keeps the permission of the matching NAV_GROUPS item.
export const BASIC_NAV: BasicEntry[] = [
  {
    path: "/", label: "Home", permission: P.dashboard,
    tabs: [
      { path: "/", label: "Dashboard", permission: P.dashboard },
      { path: "/setup", label: "Setup checklist", adminOnly: true, brandOnly: true },
    ],
  },
  { path: "/orders", label: "Orders", permission: P.ordersView },
  {
    path: "/products", label: "Products", permission: P.catalogueView,
    tabs: [
      { path: "/products", label: "Products", permission: P.catalogueView },
      { path: "/categories", label: "Categories", permission: P.catalogueView },
      { path: "/inventory", label: "Stock", permission: P.catalogueView },
    ],
  },
  { path: "/customers", label: "Customers", permission: P.customersView },
  { path: "/coupons", label: "Coupons", permission: P.couponsView },
  { path: "/reviews", label: "Reviews", permission: P.reviewsView },
  {
    path: "/customise", label: "My store", adminOnly: true, brandOnly: true,
    tabs: [
      { path: "/customise", label: "Look & banners", adminOnly: true, brandOnly: true },
      { path: "/store", label: "Store details", adminOnly: true, brandOnly: true },
      { path: "/cms", label: "Website pages", permission: P.cmsView },
    ],
  },
  {
    path: "/payments", label: "Payments", permission: P.paymentsView,
    tabs: [
      { path: "/payments", label: "Payments received", permission: P.paymentsView },
      { path: "/cod", label: "Cash on delivery", permission: P.paymentsView },
      { path: "/online-payments", label: "Online payments", permission: P.settingsView },
    ],
  },
  { path: "/delivery", label: "Delivery", permission: P.settingsView },
  { path: "/billing", label: "Plan & billing", adminOnly: true, brandOnly: true },
];

// Pages Basic does not include: hidden from its menu, and an upgrade notice if opened directly.
// No GST on Basic (user, 2026-12-18): the backend charges none, so its GST page is hidden too.
export const BASIC_HIDDEN = [
  "/reports", "/analytics", "/campaigns", "/lookbooks", "/ai-studio", "/team", "/staff", "/users", "/roles",
  "/activity", "/audit-logs", "/return-reasons", "/integrations", "/gst",
];

/** Whether `pathname` is `path` or a page under it ("/" matches only itself). */
export const onPath = (pathname: string, path: string) =>
  path === "/" ? pathname === "/" : pathname === path || pathname.startsWith(`${path}/`);
