import { NavLink } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { useFlags } from "../flags/FlagsContext";
import { isBasic } from "../features/billing/basic";
import { usePlanState } from "../features/billing/PlanGate";
import { BASIC_NAV, NAV_GROUPS } from "../routes";
import { useBasicEntry, useEntryTarget } from "./BasicTabs";
import NavIcon from "./NavIcon";
import BrandSwitcher from "./BrandSwitcher";
import SidebarProfile from "./SidebarProfile";

// Shows only the screens the signed-in account may open.
function Sidebar({ open, onNavigate }: { open: boolean; onNavigate: () => void }) {
  const { can, isAdmin, brandId } = useAuth();
  const flags = useFlags();
  const { billing, ready } = usePlanState();
  const basic = isBasic(billing);
  const target = useEntryTarget();
  const current = useBasicEntry();
  return (
    <nav id="admin-navigation" className={`admin-sidebar${open ? " open" : ""}`} aria-label="Admin sections">
      <div className="brand"><span className="brand-name">Ecomme</span><span className="brand-caption">COMMERCE</span><span className="brand-workspace">Admin workspace</span></div>
      <button type="button" className="sidebar-close" onClick={onNavigate} aria-label="Close menu">×</button>
      <BrandSwitcher onNavigate={onNavigate} />
      <div className="sidebar-navigation">
      {ready && basic && BASIC_NAV.filter((item) => target(item) !== null).map((item) => (
        <NavLink key={item.path} to={target(item)!} end={target(item) === "/"} onClick={onNavigate}
          className={({ isActive }) => (isActive || current?.path === item.path ? "active" : undefined)}>
          <NavIcon path={item.path} /><span>{item.label}</span>
        </NavLink>
      ))}
      {ready && !basic && NAV_GROUPS.map((group) => {
        const items = group.items.filter(
          (item) => (!item.flag || flags[item.flag]) && (!item.brandOnly || !!brandId) && (item.adminOnly ? isAdmin : !item.permission || can(item.permission)),
        );
        if (items.length === 0) return null;
        return (
          <div key={group.title}>
            <div className="nav-group">{group.title}</div>
            {items.map((item) => (
              <NavLink key={item.path} to={item.path} end={item.path === "/"} onClick={onNavigate}>
                <NavIcon path={item.path} /><span>{item.label}</span>
              </NavLink>
            ))}
          </div>
        );
      })}
      </div>
      <SidebarProfile onNavigate={onNavigate} />
    </nav>
  );
}

export default Sidebar;
