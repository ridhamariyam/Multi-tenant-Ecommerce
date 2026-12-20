import { useLocation } from "react-router-dom";
import { BASIC_NAV, NAV_GROUPS } from "../routes";
import Notifications from "./Notifications";
import { useAuth } from "../auth/AuthContext";
import SupportWhatsApp from "../components/common/SupportWhatsApp";
import { isBasic } from "../features/billing/basic";
import { usePlanState } from "../features/billing/PlanGate";

function Header({ onToggleMenu, menuOpen, showGuide = false, onOpenGuide }: { onToggleMenu: () => void; menuOpen: boolean; showGuide?: boolean; onOpenGuide?: () => void }) {
  const { brandId } = useAuth();
  const { pathname } = useLocation();
  const { billing } = usePlanState();
  const basicPages = [...BASIC_NAV.flatMap((entry) => entry.tabs ?? []), ...BASIC_NAV];
  const fullPages = NAV_GROUPS.flatMap((group) => group.items);
  // Basic names its pages its own way ("Sales report", "Stock"); the title follows the menu the store sees.
  const section = (isBasic(billing) ? [...basicPages, ...fullPages] : [...fullPages, ...basicPages])
    .find((item) => item.path === "/" ? pathname === "/" : pathname === item.path || pathname.startsWith(`${item.path}/`));
  return (
    <header className="admin-header">
      <button className="menu-toggle" onClick={onToggleMenu} aria-label="Toggle menu" aria-expanded={menuOpen} aria-controls="admin-navigation">
        ☰
      </button>
      <div className="header-location"><strong>{pathname === "/profile" ? "Profile" : pathname === "/settings" ? "Settings" : section?.label ?? "Dashboard"}</strong></div>
      {showGuide && <button type="button" className="header-help-button" onClick={onOpenGuide} aria-label="Show page guidance">Help</button>}
      {brandId && <SupportWhatsApp className="header-icon-button header-support" label="WhatsApp support" iconOnly />}
      <Notifications />
    </header>
  );
}

export default Header;
