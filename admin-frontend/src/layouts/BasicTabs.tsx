import { NavLink, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { hasFeature, isBasic } from "../features/billing/basic";
import { usePlanState } from "../features/billing/PlanGate";
import { BASIC_NAV, onPath } from "../routes";
import type { BasicEntry, BasicTab } from "../routes";

/** The tabs a signed-in account may open: the same rules as the sidebar. */
export function useVisible() {
  const { can, isAdmin, brandId } = useAuth();
  const { billing } = usePlanState();
  return (item: BasicTab) =>
    (!item.brandOnly || !!brandId) &&
    (item.adminOnly ? isAdmin : !item.permission || can(item.permission)) &&
    (!item.feature || (!!billing && hasFeature(billing, item.feature)));
}

/** Where a menu entry opens for this account: its own page, else its first page they may open; null = hidden. */
export function useEntryTarget() {
  const visible = useVisible();
  return (entry: BasicEntry) => (visible(entry) ? entry.path : entry.tabs?.find(visible)?.path ?? null);
}

/** On Basic: the menu entry the current page belongs to (by its own path or one of its tabs). */
export function useBasicEntry() {
  const { pathname } = useLocation();
  return BASIC_NAV.find((entry) => (entry.tabs ?? [entry]).some((tab) => onPath(pathname, tab.path)));
}

/** Basic only: a strip linking the sibling pages of the current menu entry. */
export default function BasicTabs() {
  const { billing } = usePlanState();
  const visible = useVisible();
  const entry = useBasicEntry();
  if (!isBasic(billing) || !entry?.tabs) return null;
  const tabs = entry.tabs.filter(visible);
  if (tabs.length < 2) return null;
  return (
    <nav className="basic-tabs" aria-label={`${entry.label} pages`}>
      {tabs.map((tab) => (
        <NavLink key={tab.path} to={tab.path} end={tab.path === "/"}>{tab.label}</NavLink>
      ))}
    </nav>
  );
}
