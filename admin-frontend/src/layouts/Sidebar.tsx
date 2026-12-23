import { Link, NavLink } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { useFlags } from "../flags/FlagsContext";
import { hasFeature, isBasic } from "../features/billing/basic";
import { usePlanState } from "../features/billing/PlanGate";
import { BASIC_LOCKED, BASIC_NAV, NAV_GROUPS, screenFor } from "../routes";
import type { NavItem } from "../routes";
import { useBasicEntry, useEntryTarget } from "./BasicTabs";
import NavIcon from "./NavIcon";
import BrandSwitcher from "./BrandSwitcher";
import SidebarProfile from "./SidebarProfile";
import logoWhite from "../features/ecommee-auth/logo-white.svg";

const logoSrc = typeof logoWhite === "string" ? logoWhite : (logoWhite as { src: string }).src;

// Shows only the screens the signed-in account may open.
function Sidebar({ open, onNavigate }: { open: boolean; onNavigate: () => void }) {
  const { can, isAdmin, brandId } = useAuth();
  const flags = useFlags();
  const { billing, ready } = usePlanState();
  const basic = isBasic(billing);
  const target = useEntryTarget();
  const current = useBasicEntry();
  const allowed = (item: NavItem) =>
    (!item.flag || flags[item.flag] || (!!item.soon && flags[item.soon])) && (!item.brandOnly || !!brandId) && (item.adminOnly ? isAdmin : !item.permission || can(item.permission));
  // On Basic, a Pro screen the team switched on for this store is a normal entry, not a locked one.
  const proScreens = basic ? BASIC_LOCKED.filter(allowed) : [];
  const unlocked = proScreens.filter((item) => !!item.feature && hasFeature(billing, item.feature));
  const locked = proScreens.filter((item) => !unlocked.includes(item));
  return (
    <nav id="admin-navigation" className={`admin-sidebar${open ? " open" : ""}`} aria-label="Admin sections">
      <div className="brand"><img className="brand-logo" src={logoSrc} alt="Ecommee" width={163} height={34} /><span className="brand-workspace">Your dashboard</span></div>
      <button type="button" className="sidebar-close" onClick={onNavigate} aria-label="Close menu">×</button>
      <BrandSwitcher onNavigate={onNavigate} />
      <div className="sidebar-navigation">
      {ready && basic && BASIC_NAV.filter((item) => target(item) !== null).map((item) => (
        <NavLink key={item.path} to={target(item)!} end={target(item) === "/"} onClick={onNavigate}
          className={({ isActive }) => (isActive || current?.path === item.path ? "active" : undefined)}>
          <NavIcon path={item.path} /><span>{item.label}</span>
        </NavLink>
      ))}
      {ready && basic && unlocked.map((item) => (
        <NavLink key={item.path} to={item.path} onClick={onNavigate}>
          <NavIcon path={item.path} /><span>{item.label}</span>
        </NavLink>
      ))}
      {/* Pro's screens as one entry (the plan page lists them), so the menu fits the screen without scrolling. */}
      {ready && basic && locked.length > 0 && isAdmin && !!brandId && (
        <Link to="/billing" onClick={onNavigate} className="nav-locked nav-pro">
          <NavIcon path="pro" /><span>More on Pro</span><LockIcon />
        </Link>
      )}
      {ready && !basic && NAV_GROUPS.map((group) => {
        // An extra the store doesn't have is hidden; a Pro screen it doesn't have shows locked.
        const items = group.items.filter(
          (item) => allowed(item) && (!item.feature || hasFeature(billing, item.feature) || !screenFor(item.path)?.extra),
        );
        if (items.length === 0) return null;
        return (
          <div key={group.title}>
            <div className="nav-group">{group.title}</div>
            {items.map((item) => {
              const locked = !!item.feature && !hasFeature(billing, item.feature);
              return (
                <NavLink key={item.path} to={item.path} end={item.path === "/"} onClick={onNavigate}
                  className={({ isActive }) => [locked ? "nav-locked" : "", isActive ? "active" : ""].join(" ").trim() || undefined}>
                  <NavIcon path={item.path} /><span>{item.label}</span>{locked && <LockIcon />}
                  {!!item.flag && !flags[item.flag] && <span className="nav-soon">Soon</span>}
                </NavLink>
              );
            })}
          </div>
        );
      })}
      </div>
      <SidebarProfile onNavigate={onNavigate} />
    </nav>
  );
}

function LockIcon() {
  return (
    <svg className="nav-lock" aria-label="Available on Pro" role="img" viewBox="0 0 24 24" width="12" height="12" fill="currentColor">
      <path d="M12 2a5 5 0 0 0-5 5v3H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8a2 2 0 0 0-2-2h-1V7a5 5 0 0 0-5-5Zm-3 8V7a3 3 0 1 1 6 0v3H9Z" />
    </svg>
  );
}

export default Sidebar;
